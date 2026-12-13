"""DynamoDB and S3 persistence layer for BioOps FinOps."""

from __future__ import annotations

import json
import logging
import os
import time
from decimal import Decimal
from typing import Any, Optional

try:
    import boto3
    from boto3.dynamodb.conditions import Key
    from botocore.exceptions import ClientError
except ImportError:  # Local unit-test fallback when boto3 is not installed
    boto3 = None  # type: ignore[assignment]

    class Key:  # type: ignore[no-redef]
        def __init__(self, name: str) -> None:
            self.name = name

        def eq(self, value: Any) -> tuple[str, Any]:
            return (self.name, value)

    class ClientError(Exception):  # type: ignore[no-redef]
        def __init__(self, error_response: dict[str, Any], operation_name: str) -> None:
            self.response = error_response
            self.operation_name = operation_name
            super().__init__(str(error_response))

logger = logging.getLogger(__name__)

CACHE_TTL_SECONDS = 7 * 24 * 3600  # 7 days

_dynamodb_resource: Any = None
_s3_client: Any = None


def _get_dynamodb_table(table_name: str, region_name: str) -> Any:
    global _dynamodb_resource
    if _dynamodb_resource is None:
        _dynamodb_resource = boto3.resource("dynamodb", region_name=region_name)
    return _dynamodb_resource.Table(table_name)


def _get_s3_client(region_name: str) -> Any:
    global _s3_client
    if _s3_client is None:
        _s3_client = boto3.client("s3", region_name=region_name)
    return _s3_client


def to_dynamodb_types(obj: Any) -> Any:
    """Recursively convert floats to Decimal for DynamoDB serialization."""
    if isinstance(obj, float):
        return Decimal(str(obj))
    if isinstance(obj, dict):
        return {k: to_dynamodb_types(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [to_dynamodb_types(v) for v in obj]
    return obj


def from_dynamodb_types(obj: Any) -> Any:
    """Recursively convert Decimal back to int/float for JSON serialization."""
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    if isinstance(obj, dict):
        return {k: from_dynamodb_types(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [from_dynamodb_types(v) for v in obj]
    return obj


class FinOpsStorage:
    """Encapsulates DynamoDB cache/history and S3 artifact storage."""

    def __init__(
        self,
        table_name: Optional[str] = None,
        bucket_name: Optional[str] = None,
        region_name: Optional[str] = None,
        table: Any = None,
        s3_client: Any = None,
    ) -> None:
        self.region_name = region_name or os.environ.get("AWS_REGION", "us-east-2")
        self.table_name = table_name or os.environ.get("AUDITS_TABLE_NAME", "")
        self.bucket_name = bucket_name or os.environ.get("DATA_BUCKET_NAME", "")
        self._table = table
        self._s3 = s3_client

    @property
    def table(self) -> Any:
        if self._table is None and self.table_name:
            self._table = _get_dynamodb_table(self.table_name, self.region_name)
        return self._table

    @property
    def s3(self) -> Any:
        if self._s3 is None and self.bucket_name:
            self._s3 = _get_s3_client(self.region_name)
        return self._s3

    def get_cached_analysis(self, content_hash: str) -> Optional[dict[str, Any]]:
        """Look up a previously computed analysis by SHA-256 content_hash."""
        if self.table is None:
            return None
        try:
            resp = self.table.get_item(
                Key={"PK": f"CACHE#{content_hash}", "SK": "RESULT"}
            )
            item = resp.get("Item")
            if not item:
                return None
            return from_dynamodb_types(item)
        except ClientError as exc:
            logger.warning("DynamoDB cache lookup failed: %s", exc)
            return None

    def save_analysis(
        self,
        report: dict[str, Any],
        trace_content: str,
        ai_diagnosis: dict[str, Any],
        bedrock_usage: dict[str, Any],
        cache_status: str,
    ) -> dict[str, str]:
        """Persist raw trace, optimized config, full report in S3 and index/cache in DynamoDB."""
        analysis_id = report["analysis_id"]
        content_hash = report["content_hash"]
        generated_at = report["generated_at"]
        s3_prefix = f"analyses/{analysis_id}"
        report_key = f"{s3_prefix}/report.json"
        trace_key = f"{s3_prefix}/trace.txt"
        config_key = f"{s3_prefix}/nextflow.config"

        if self.s3 is not None and self.bucket_name:
            self.s3.put_object(
                Bucket=self.bucket_name,
                Key=trace_key,
                Body=trace_content.encode("utf-8"),
                ContentType="text/plain; charset=utf-8",
            )
            self.s3.put_object(
                Bucket=self.bucket_name,
                Key=config_key,
                Body=report["optimized_config"]["content"].encode("utf-8"),
                ContentType="text/plain; charset=utf-8",
            )
            self.s3.put_object(
                Bucket=self.bucket_name,
                Key=report_key,
                Body=json.dumps(report, ensure_ascii=True, indent=2).encode("utf-8"),
                ContentType="application/json; charset=utf-8",
            )

        if self.table is not None:
            ttl_ts = int(time.time()) + CACHE_TTL_SECONDS
            summary_fields = {
                "analysis_id": analysis_id,
                "content_hash": content_hash,
                "pipeline_name": report["pipeline_name"],
                "region": report["region"],
                "generated_at": generated_at,
                "total_tasks": report["metrics"]["total_tasks"],
                "oom_failures": report["metrics"]["oom_failures"],
                "savings_pct": report["savings_usd"]["savings_pct"],
                "current_monthly_usd": report["savings_usd"]["current_monthly_usd"],
                "optimized_monthly_usd": report["savings_usd"]["optimized_monthly_usd"],
                "monthly_savings_usd": report["savings_usd"]["monthly_savings_usd"],
                "cache_status": cache_status,
                "s3_report_key": report_key,
                "ttl": ttl_ts,
            }

            # 1. History timeline entry (sorted newest-first via Query)
            self.table.put_item(
                Item=to_dynamodb_types(
                    {
                        "PK": "AUDIT",
                        "SK": f"{generated_at}#{analysis_id}",
                        **summary_fields,
                    }
                )
            )

            # 2. Direct detail lookup by analysis_id
            self.table.put_item(
                Item=to_dynamodb_types(
                    {
                        "PK": f"ANALYSIS#{analysis_id}",
                        "SK": "METADATA",
                        **summary_fields,
                    }
                )
            )

            # 3. Deterministic SHA-256 cache entry (only store LIVE Bedrock responses)
            if cache_status == "MISS" and bedrock_usage.get("bedrock_status") == "LIVE":
                self.table.put_item(
                    Item=to_dynamodb_types(
                        {
                            "PK": f"CACHE#{content_hash}",
                            "SK": "RESULT",
                            "analysis_id": analysis_id,
                            "content_hash": content_hash,
                            "s3_report_key": report_key,
                            "ai_diagnosis": ai_diagnosis,
                            "original_bedrock_usage": bedrock_usage,
                            "cached_at": generated_at,
                            "ttl": ttl_ts,
                        }
                    )
                )

        return {
            "report_key": report_key,
            "trace_key": trace_key,
            "config_key": config_key,
        }

    def list_history(self, limit: int = 20) -> list[dict[str, Any]]:
        """Return recent audit summaries ordered newest first."""
        if self.table is None:
            return []
        resp = self.table.query(
            KeyConditionExpression=Key("PK").eq("AUDIT"),
            ScanIndexForward=False,
            Limit=max(1, min(limit, 50)),
        )
        items = resp.get("Items", [])
        result: list[dict[str, Any]] = []
        for raw in items:
            clean = from_dynamodb_types(raw)
            clean.pop("PK", None)
            clean.pop("SK", None)
            clean.pop("ttl", None)
            result.append(clean)
        return result

    def get_analysis_by_id(self, analysis_id: str) -> Optional[dict[str, Any]]:
        """Fetch full analysis report by analysis_id from DynamoDB + S3."""
        if self.table is None:
            return None
        resp = self.table.get_item(
            Key={"PK": f"ANALYSIS#{analysis_id}", "SK": "METADATA"}
        )
        meta = resp.get("Item")
        if not meta:
            return None
        clean_meta = from_dynamodb_types(meta)
        report_key = clean_meta.get("s3_report_key")

        if report_key and self.s3 is not None and self.bucket_name:
            try:
                obj = self.s3.get_object(Bucket=self.bucket_name, Key=report_key)
                body = obj["Body"].read().decode("utf-8")
                return json.loads(body)
            except ClientError as exc:
                logger.warning("S3 get_object failed for %s: %s", report_key, exc)

        clean_meta.pop("PK", None)
        clean_meta.pop("SK", None)
        clean_meta.pop("ttl", None)
        return clean_meta

    def delete_analysis(
        self, analysis_id: str, generated_at: Optional[str] = None
    ) -> bool:
        """Delete a single audit entry from DynamoDB history (and metadata if last copy)."""
        if self.table is None:
            return False

        if generated_at:
            self.table.delete_item(
                Key={"PK": "AUDIT", "SK": f"{generated_at}#{analysis_id}"}
            )
            # Only remove METADATA if no other AUDIT row still references this analysis_id
            remaining = self.list_history(limit=50)
            still_referenced = any(
                item.get("analysis_id") == analysis_id for item in remaining
            )
            if not still_referenced:
                self.table.delete_item(
                    Key={"PK": f"ANALYSIS#{analysis_id}", "SK": "METADATA"}
                )
            return True

        resp = self.table.get_item(
            Key={"PK": f"ANALYSIS#{analysis_id}", "SK": "METADATA"}
        )
        meta = resp.get("Item")
        if not meta:
            return False

        meta_ts = meta.get("generated_at")
        self.table.delete_item(
            Key={"PK": f"ANALYSIS#{analysis_id}", "SK": "METADATA"}
        )
        if meta_ts:
            self.table.delete_item(
                Key={"PK": "AUDIT", "SK": f"{meta_ts}#{analysis_id}"}
            )
        return True

    def clear_history(self) -> int:
        """Delete all audit history entries from DynamoDB."""
        if self.table is None:
            return 0
        deleted = 0
        last_key: Optional[dict[str, Any]] = None
        while True:
            kwargs: dict[str, Any] = {
                "KeyConditionExpression": Key("PK").eq("AUDIT"),
            }
            if last_key:
                kwargs["ExclusiveStartKey"] = last_key
            resp = self.table.query(**kwargs)
            items = resp.get("Items", [])
            if not items:
                break
            seen_keys: set[tuple[str, str]] = set()
            with self.table.batch_writer(overwrite_by_pkeys=["PK", "SK"]) as batch:
                for item in items:
                    audit_key = (item["PK"], item["SK"])
                    if audit_key not in seen_keys:
                        seen_keys.add(audit_key)
                        batch.delete_item(Key={"PK": item["PK"], "SK": item["SK"]})
                        deleted += 1
                    aid = item.get("analysis_id")
                    if aid:
                        meta_key = (f"ANALYSIS#{aid}", "METADATA")
                        if meta_key not in seen_keys:
                            seen_keys.add(meta_key)
                            batch.delete_item(
                                Key={"PK": meta_key[0], "SK": meta_key[1]}
                            )
            last_key = resp.get("LastEvaluatedKey")
            if not last_key:
                break
        return deleted
