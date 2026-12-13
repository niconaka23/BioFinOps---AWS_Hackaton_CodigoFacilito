"""AWS Lambda HTTP API handler for BioOps FinOps."""

from __future__ import annotations

import base64
import json
import logging
import os
from typing import Any, Optional

from bedrock_client import DEFAULT_MODEL_ID, generate_ai_diagnosis
from finops_engine import AWS_REGION, analyze_pipeline
from finops_engine.analyzer import CONTRACT_SCHEMA_VERSION
from sample_loader import get_sample, list_samples
from storage import FinOpsStorage

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

MAX_PAYLOAD_BYTES = 1_500_000  # 1.5 MB guard for trace uploads


def _cors_headers() -> dict[str, str]:
    origin = os.environ.get("ALLOWED_ORIGIN", "*")
    return {
        "Content-Type": "application/json; charset=utf-8",
        "Access-Control-Allow-Origin": origin,
        "Access-Control-Allow-Headers": "Content-Type,Authorization",
        "Access-Control-Allow-Methods": "GET,POST,DELETE,OPTIONS",
    }


def _response(status_code: int, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "statusCode": status_code,
        "headers": _cors_headers(),
        "body": json.dumps(payload, ensure_ascii=True),
    }


def _parse_json_body(event: dict[str, Any]) -> dict[str, Any]:
    raw_body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw_bytes = base64.b64decode(raw_body)
        if len(raw_bytes) > MAX_PAYLOAD_BYTES:
            raise ValueError("Payload exceeds maximum allowed size (1.5 MB).")
        raw_body = raw_bytes.decode("utf-8")
    else:
        if len(raw_body.encode("utf-8")) > MAX_PAYLOAD_BYTES:
            raise ValueError("Payload exceeds maximum allowed size (1.5 MB).")

    if not raw_body.strip():
        raise ValueError("Request body is empty.")

    try:
        parsed = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON payload: {exc.msg}") from exc

    if not isinstance(parsed, dict):
        raise ValueError("JSON body must be an object.")
    return parsed


def _parse_int_param(value: Any, default: int, field_name: str) -> int:
    if value is None:
        raise ValueError(f"Parameter '{field_name}' cannot be null.")
    if isinstance(value, bool):
        raise ValueError(f"Parameter '{field_name}' must be an integer.")
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Parameter '{field_name}' must be a valid integer.") from exc


def _handle_analyze(
    body: dict[str, Any],
    storage: FinOpsStorage,
    bedrock_client: Any = None,
) -> dict[str, Any]:
    sample_id = body.get("sample_id")
    trace_content = body.get("trace_content")
    pipeline_name = body.get("pipeline_name")

    if sample_id:
        sample = get_sample(str(sample_id))
        if not sample:
            return _response(404, {"error": f"Unknown sample_id: {sample_id}"})
        trace_content = sample["trace_content"]
        if not pipeline_name:
            pipeline_name = sample["pipeline_name"]

    if not trace_content or not str(trace_content).strip():
        return _response(
            400,
            {"error": "Provide either 'sample_id' or non-empty 'trace_content'."},
        )

    config_content = body.get("config_content")
    log_content = body.get("log_content")
    safety_margin_pct = (
        _parse_int_param(body["safety_margin_pct"], 25, "safety_margin_pct")
        if "safety_margin_pct" in body
        else 25
    )
    monthly_runs = (
        _parse_int_param(body["monthly_runs"], 100, "monthly_runs")
        if "monthly_runs" in body
        else 100
    )
    prefer_spot = bool(body.get("prefer_spot", True))
    prefer_graviton = bool(body.get("prefer_graviton", True))
    bypass_cache = bool(body.get("bypass_cache", False))

    contract = analyze_pipeline(
        trace_content=str(trace_content),
        config_content=str(config_content) if config_content else None,
        log_content=str(log_content) if log_content else None,
        pipeline_name=str(pipeline_name or "nextflow-pipeline"),
        safety_margin_pct=safety_margin_pct,
        monthly_runs=monthly_runs,
        prefer_spot=prefer_spot,
        prefer_graviton=prefer_graviton,
    )

    content_hash = contract["content_hash"]
    cached_item: Optional[dict[str, Any]] = None
    if not bypass_cache:
        cached_item = storage.get_cached_analysis(content_hash)

    if cached_item and cached_item.get("ai_diagnosis"):
        ai_diagnosis = cached_item["ai_diagnosis"]
        original_usage = cached_item.get("original_bedrock_usage", {})
        finops_transparency = {
            "cache_status": "HIT",
            "bedrock_status": "CACHED",
            "model_id": original_usage.get(
                "model_id", os.environ.get("BEDROCK_MODEL_ID", DEFAULT_MODEL_ID)
            ),
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "bedrock_cost_usd": 0.0,
            "saved_bedrock_cost_usd": float(
                original_usage.get("bedrock_cost_usd", 0.0)
            ),
            "cached_from_analysis_id": cached_item.get("analysis_id"),
        }
        cache_status = "HIT"
    else:
        bedrock_result = generate_ai_diagnosis(
            prompt_context=contract["bedrock_prompt_context"],
            client=bedrock_client,
        )
        ai_diagnosis = bedrock_result["diagnosis"]
        usage = bedrock_result["usage"]
        finops_transparency = {
            "cache_status": "MISS",
            **usage,
        }
        cache_status = "MISS"

    full_report = {
        **contract,
        "ai_diagnosis": ai_diagnosis,
        "finops_transparency": finops_transparency,
    }

    storage_refs = storage.save_analysis(
        report=full_report,
        trace_content=str(trace_content),
        ai_diagnosis=ai_diagnosis,
        bedrock_usage=finops_transparency,
        cache_status=cache_status,
    )
    full_report["storage"] = storage_refs

    return _response(200, full_report)


def handler(
    event: dict[str, Any],
    context: Any = None,
    *,
    storage: Optional[FinOpsStorage] = None,
    bedrock_client: Any = None,
) -> dict[str, Any]:
    """API Gateway HTTP API v2.0 entrypoint."""
    method = (
        event.get("requestContext", {}).get("http", {}).get("method")
        or event.get("httpMethod")
        or "GET"
    ).upper()
    path = event.get("rawPath") or event.get("path") or "/"
    path = path.rstrip("/") or "/"

    if method == "OPTIONS":
        return _response(200, {"ok": True})

    active_storage = storage or FinOpsStorage()

    try:
        if method == "GET" and path == "/health":
            return _response(
                200,
                {
                    "status": "ok",
                    "service": "bioops-finops-api",
                    "schema_version": CONTRACT_SCHEMA_VERSION,
                    "region": os.environ.get("AWS_REGION", AWS_REGION),
                    "bedrock_model_id": os.environ.get(
                        "BEDROCK_MODEL_ID", DEFAULT_MODEL_ID
                    ),
                },
            )

        if method == "GET" and path == "/samples":
            return _response(200, {"samples": list_samples()})

        if method == "POST" and path == "/analyze":
            body = _parse_json_body(event)
            return _handle_analyze(
                body=body,
                storage=active_storage,
                bedrock_client=bedrock_client,
            )

        if method == "GET" and path == "/history":
            query_params = event.get("queryStringParameters") or {}
            limit = (
                _parse_int_param(query_params["limit"], 20, "limit")
                if "limit" in query_params
                else 20
            )
            items = active_storage.list_history(limit=limit)
            return _response(200, {"items": items, "count": len(items)})

        if method == "GET" and path.startswith("/history/"):
            analysis_id = (
                (event.get("pathParameters") or {}).get("id")
                or path.split("/history/", 1)[1]
            ).strip()
            if not analysis_id:
                return _response(400, {"error": "Missing analysis id."})
            item = active_storage.get_analysis_by_id(analysis_id)
            if not item:
                return _response(404, {"error": f"Analysis not found: {analysis_id}"})
            return _response(200, item)

        if method == "DELETE" and path == "/history":
            deleted = active_storage.clear_history()
            return _response(200, {"deleted": deleted})

        if method == "DELETE" and path.startswith("/history/"):
            analysis_id = (
                (event.get("pathParameters") or {}).get("id")
                or path.split("/history/", 1)[1]
            ).strip()
            if not analysis_id:
                return _response(400, {"error": "Missing analysis id."})
            query_params = event.get("queryStringParameters") or {}
            generated_at = query_params.get("generated_at")
            deleted = active_storage.delete_analysis(
                analysis_id, generated_at=generated_at
            )
            if not deleted:
                return _response(404, {"error": f"Analysis not found: {analysis_id}"})
            return _response(200, {"deleted": True, "analysis_id": analysis_id})

        return _response(404, {"error": f"Route not found: {method} {path}"})

    except ValueError as exc:
        return _response(400, {"error": str(exc)})
    except Exception as exc:
        logger.exception("Unhandled error processing %s %s", method, path)
        return _response(500, {"error": "Internal server error", "detail": str(exc)})
