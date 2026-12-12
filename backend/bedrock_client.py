"""Amazon Bedrock Converse API client for BioOps FinOps AI diagnosis."""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any, Optional

try:
    import boto3
    from botocore.config import Config
    from botocore.exceptions import BotoCoreError, ClientError
except ImportError:  # Local unit-test fallback when boto3 is not installed
    boto3 = None  # type: ignore[assignment]
    Config = None  # type: ignore[assignment]

    class BotoCoreError(Exception):  # type: ignore[no-redef]
        pass

    class ClientError(Exception):  # type: ignore[no-redef]
        def __init__(self, error_response: dict[str, Any], operation_name: str) -> None:
            self.response = error_response
            self.operation_name = operation_name
            super().__init__(str(error_response))

logger = logging.getLogger(__name__)

DEFAULT_MODEL_ID = "us.amazon.nova-lite-v1:0"
DEFAULT_MAX_TOKENS = 900

# Amazon Nova Lite on-demand pricing (USD per 1,000 tokens, us-east-2)
NOVA_LITE_INPUT_USD_PER_1K = 0.00006
NOVA_LITE_OUTPUT_USD_PER_1K = 0.00024

_bedrock_client: Any = None


def _get_bedrock_client(region_name: str) -> Any:
    global _bedrock_client
    if _bedrock_client is None:
        _bedrock_client = boto3.client(
            "bedrock-runtime",
            region_name=region_name,
            config=Config(
                retries={"max_attempts": 5, "mode": "adaptive"},
                connect_timeout=5,
                read_timeout=20,
            ),
        )
    return _bedrock_client


def calculate_bedrock_cost_usd(input_tokens: int, output_tokens: int) -> float:
    """Compute exact USD cost for Amazon Nova Lite token usage."""
    in_cost = (max(0, input_tokens) / 1000.0) * NOVA_LITE_INPUT_USD_PER_1K
    out_cost = (max(0, output_tokens) / 1000.0) * NOVA_LITE_OUTPUT_USD_PER_1K
    return round(in_cost + out_cost, 6)


def _extract_json_block(text: str) -> Optional[dict[str, Any]]:
    """Extract JSON object from model output, tolerating markdown code fences."""
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    else:
        brace_start = cleaned.find("{")
        brace_end = cleaned.rfind("}")
        if brace_start != -1 and brace_end > brace_start:
            cleaned = cleaned[brace_start : brace_end + 1]
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        return None
    return None


def _build_deterministic_fallback(
    prompt_context: dict[str, Any],
    reason: str,
) -> dict[str, Any]:
    """Build a reliable deterministic diagnosis when Bedrock is unavailable."""
    pipeline = prompt_context.get("pipeline_name", "nextflow-pipeline")
    savings_pct = prompt_context.get("savings_pct", 0.0)
    monthly_savings = prompt_context.get("monthly_savings_usd", 0.0)
    oom_count = prompt_context.get("oom_alerts_count", 0)
    top_procs = prompt_context.get("top_processes", [])

    root_causes: list[str] = []
    recommendations: list[str] = []

    for proc in top_procs[:4]:
        pname = proc.get("process_name", "PROCESS")
        status = proc.get("status", "OK")
        req_mem = proc.get("req_mem_gb", 0)
        peak_rss = proc.get("peak_rss_gb", 0)
        rec_mem = proc.get("rec_mem_gb", 0)
        if status == "OOM_FAILED":
            root_causes.append(
                f"{pname} alcanzo {peak_rss} GB de RAM sobre {req_mem} GB solicitados y fallo por OOM (exit 137)."
            )
            recommendations.append(
                f"Aumentar memoria base de {pname} a {rec_mem} GB con errorStrategy='retry' escalando por task.attempt."
            )
        elif status == "OVERPROVISIONED":
            root_causes.append(
                f"{pname} solicito {req_mem} GB pero solo uso {peak_rss} GB pico, generando desperdicio en EC2."
            )
            recommendations.append(
                f"Reducir asignacion de {pname} a {rec_mem} GB y migrar a instancias Graviton/Spot."
            )

    if not root_causes:
        root_causes.append(
            f"El pipeline {pipeline} presenta oportunidades de ahorro cambiando de On-Demand x86_64 a Graviton Spot."
        )
    if not recommendations:
        recommendations.append(
            "Aplicar el archivo nextflow.config optimizado con margenes de seguridad y reintentos dinamicos."
        )

    summary = (
        f"Diagnostico determinista para {pipeline}: se estima un ahorro del {savings_pct}% "
        f"(USD {monthly_savings}/mes) con {oom_count} fallo(s) OOM detectados."
    )

    return {
        "executive_summary": summary,
        "root_causes": root_causes,
        "recommendations": recommendations,
        "graviton_notes": "Verificar imagenes Docker/Biocontainers multi-arch (linux/arm64) antes de activar Graviton en todos los procesos.",
        "spot_risk_assessment": "Usar colas Spot con maxRetries=3 y captura de exitStatus 143 para tolerar interrupciones sin perder progreso.",
        "fallback_reason": reason,
    }


def generate_ai_diagnosis(
    prompt_context: dict[str, Any],
    client: Any = None,
    model_id: Optional[str] = None,
    region_name: Optional[str] = None,
    max_tokens: int = DEFAULT_MAX_TOKENS,
) -> dict[str, Any]:
    """Call Amazon Bedrock Converse API to produce structured FinOps diagnosis."""
    resolved_region = region_name or os.environ.get("AWS_REGION", "us-east-2")
    resolved_model = model_id or os.environ.get("BEDROCK_MODEL_ID", DEFAULT_MODEL_ID)
    runtime_client = client or _get_bedrock_client(resolved_region)

    system_prompt = (
        "Eres un arquitecto FinOps de AWS especializado en pipelines bioinformaticos Nextflow/nf-core. "
        "Analiza el resumen JSON de metricas reales y responde UNICAMENTE con un objeto JSON valido en espanol "
        "con estas claves exactas: "
        "executive_summary (string breve de 2-3 oraciones), "
        "root_causes (lista de 2 a 4 strings concretos citando procesos y GB), "
        "recommendations (lista de 2 a 4 acciones tecnicas concretas), "
        "graviton_notes (string breve sobre compatibilidad ARM64/Biocontainers), "
        "spot_risk_assessment (string breve sobre resiliencia Spot y retry). "
        "No inventes cifras fuera del JSON recibido."
    )

    user_message = (
        "Genera el diagnostico FinOps estructurado para este analisis de pipeline:\n"
        + json.dumps(prompt_context, ensure_ascii=True)
    )

    try:
        response = runtime_client.converse(
            modelId=resolved_model,
            system=[{"text": system_prompt}],
            messages=[{"role": "user", "content": [{"text": user_message}]}],
            inferenceConfig={
                "maxTokens": max_tokens,
                "temperature": 0.2,
            },
        )
    except ClientError as exc:
        error_code = exc.response.get("Error", {}).get("Code", "ClientError")
        logger.warning("Bedrock Converse API ClientError (%s): %s", error_code, exc)
        return {
            "diagnosis": _build_deterministic_fallback(prompt_context, error_code),
            "usage": {
                "bedrock_status": "FALLBACK",
                "model_id": resolved_model,
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": 0,
                "bedrock_cost_usd": 0.0,
                "error_code": error_code,
            },
        }
    except BotoCoreError as exc:
        logger.warning("Bedrock Converse API BotoCoreError: %s", exc)
        return {
            "diagnosis": _build_deterministic_fallback(prompt_context, "BotoCoreError"),
            "usage": {
                "bedrock_status": "FALLBACK",
                "model_id": resolved_model,
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": 0,
                "bedrock_cost_usd": 0.0,
                "error_code": "BotoCoreError",
            },
        }

    content_blocks = response.get("output", {}).get("message", {}).get("content", [])
    raw_text = "".join(block.get("text", "") for block in content_blocks if "text" in block).strip()

    usage_meta = response.get("usage", {})
    input_tokens = int(usage_meta.get("inputTokens", 0))
    output_tokens = int(usage_meta.get("outputTokens", 0))
    cost_usd = calculate_bedrock_cost_usd(input_tokens, output_tokens)

    parsed = _extract_json_block(raw_text)
    if parsed and "executive_summary" in parsed:
        diagnosis = {
            "executive_summary": str(parsed.get("executive_summary", "")),
            "root_causes": [str(x) for x in parsed.get("root_causes", [])],
            "recommendations": [str(x) for x in parsed.get("recommendations", [])],
            "graviton_notes": str(parsed.get("graviton_notes", "")),
            "spot_risk_assessment": str(parsed.get("spot_risk_assessment", "")),
        }
    else:
        diagnosis = _build_deterministic_fallback(prompt_context, "NON_JSON_MODEL_OUTPUT")
        if raw_text:
            diagnosis["executive_summary"] = raw_text[:600]

    return {
        "diagnosis": diagnosis,
        "usage": {
            "bedrock_status": "LIVE",
            "model_id": resolved_model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
            "bedrock_cost_usd": cost_usd,
        },
    }
