"""Unit tests for BioOps FinOps Lambda handler, Bedrock Converse client, and storage."""

from __future__ import annotations

import io
import json
import sys
import unittest
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from bedrock_client import ClientError, calculate_bedrock_cost_usd, generate_ai_diagnosis
from lambda_handler import handler
from storage import FinOpsStorage


class FakeDynamoTable:
    """Minimal in-memory DynamoDB Table stub for unit testing."""

    def __init__(self) -> None:
        self.items: dict[tuple[str, str], dict[str, Any]] = {}

    def put_item(self, Item: dict[str, Any]) -> dict[str, Any]:
        self.items[(Item["PK"], Item["SK"])] = dict(Item)
        return {}

    def get_item(self, Key: dict[str, str]) -> dict[str, Any]:
        item = self.items.get((Key["PK"], Key["SK"]))
        return {"Item": dict(item)} if item else {}

    def query(
        self,
        KeyConditionExpression: Any = None,
        ScanIndexForward: bool = True,
        Limit: int = 20,
    ) -> dict[str, Any]:
        audit_items = [
            dict(v) for (pk, _), v in self.items.items() if pk == "AUDIT"
        ]
        audit_items.sort(key=lambda x: x["SK"], reverse=not ScanIndexForward)
        return {"Items": audit_items[:Limit]}

    def delete_item(self, Key: dict[str, str]) -> dict[str, Any]:
        self.items.pop((Key["PK"], Key["SK"]), None)
        return {}

    def batch_writer(self, overwrite_by_pkeys: Any = None) -> Any:
        table = self
        seen: set[tuple[str, str]] = set()

        class _Batch:
            def __enter__(self) -> "_Batch":
                return self

            def __exit__(self, *args: Any) -> None:
                return None

            def delete_item(self, Key: dict[str, str]) -> None:
                k = (Key["PK"], Key["SK"])
                if k in seen and not overwrite_by_pkeys:
                    raise ClientError(
                        {"Error": {"Code": "ValidationException", "Message": "Duplicate key in batch"}},
                        "BatchWriteItem",
                    )
                seen.add(k)
                table.delete_item(Key=Key)

        return _Batch()


class FakeS3Client:
    """Minimal in-memory S3 client stub."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}

    def put_object(
        self, Bucket: str, Key: str, Body: bytes, ContentType: str = ""
    ) -> dict[str, Any]:
        self.objects[(Bucket, Key)] = Body
        return {}

    def get_object(self, Bucket: str, Key: str) -> dict[str, Any]:
        if (Bucket, Key) not in self.objects:
            raise ClientError(
                {"Error": {"Code": "NoSuchKey", "Message": "Not found"}},
                "GetObject",
            )
        return {"Body": io.BytesIO(self.objects[(Bucket, Key)])}


class FakeBedrockClient:
    """Stub for boto3 bedrock-runtime client supporting Converse API."""

    def __init__(self, fail_with_throttle: bool = False) -> None:
        self.calls: list[dict[str, Any]] = []
        self.fail_with_throttle = fail_with_throttle

    def converse(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        if self.fail_with_throttle:
            raise ClientError(
                {
                    "Error": {
                        "Code": "ThrottlingException",
                        "Message": "Rate exceeded",
                    }
                },
                "Converse",
            )
        payload = {
            "executive_summary": "Se detectaron 2 fallos OOM y sobreaprovisionamiento significativo.",
            "root_causes": [
                "BWAMEM1_MEM alcanzo 15.9 GB sobre 16 GB y fallo con exit 137.",
                "GATK4_MARKDUPLICATES solicito 32 GB usando solo 10.4 GB.",
            ],
            "recommendations": [
                "Subir BWAMEM1_MEM y GATK4_HAPLOTYPECALLER a 28 GB con retry dinamico.",
                "Migrar tareas elegibles a instancias Graviton Spot en us-east-2.",
            ],
            "graviton_notes": "Confirmar contenedores multi-arch linux/arm64 en Biocontainers.",
            "spot_risk_assessment": "Riesgo bajo con maxRetries=3 y manejo de exit 143.",
        }
        return {
            "output": {
                "message": {
                    "role": "assistant",
                    "content": [{"text": json.dumps(payload)}],
                }
            },
            "usage": {
                "inputTokens": 420,
                "outputTokens": 180,
                "totalTokens": 600,
            },
        }


def _http_event(
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
    path_params: dict[str, str] | None = None,
) -> dict[str, Any]:
    return {
        "rawPath": path,
        "requestContext": {"http": {"method": method}},
        "body": json.dumps(body) if body is not None else None,
        "pathParameters": path_params,
    }


class TestLambdaBackend(unittest.TestCase):
    def setUp(self) -> None:
        self.fake_table = FakeDynamoTable()
        self.fake_s3 = FakeS3Client()
        self.storage = FinOpsStorage(
            table_name="BioOpsAuditsTest",
            bucket_name="bioops-data-test",
            region_name="us-east-2",
            table=self.fake_table,
            s3_client=self.fake_s3,
        )

    def test_health_and_samples(self) -> None:
        health_resp = handler(_http_event("GET", "/health"), storage=self.storage)
        self.assertEqual(health_resp["statusCode"], 200)
        health_data = json.loads(health_resp["body"])
        self.assertEqual(health_data["status"], "ok")
        self.assertEqual(health_data["region"], "us-east-2")

        samples_resp = handler(_http_event("GET", "/samples"), storage=self.storage)
        self.assertEqual(samples_resp["statusCode"], 200)
        samples_data = json.loads(samples_resp["body"])
        ids = [s["id"] for s in samples_data["samples"]]
        self.assertEqual(ids, ["sarek", "rnaseq", "mag"])

    def test_analyze_cache_miss_then_hit_and_history(self) -> None:
        bedrock = FakeBedrockClient()

        # First call: cache MISS -> invokes Bedrock Converse API
        resp1 = handler(
            _http_event("POST", "/analyze", {"sample_id": "sarek", "monthly_runs": 100}),
            storage=self.storage,
            bedrock_client=bedrock,
        )
        self.assertEqual(resp1["statusCode"], 200)
        data1 = json.loads(resp1["body"])
        self.assertEqual(data1["finops_transparency"]["cache_status"], "MISS")
        self.assertEqual(data1["finops_transparency"]["bedrock_status"], "LIVE")
        self.assertEqual(data1["finops_transparency"]["input_tokens"], 420)
        self.assertGreater(data1["finops_transparency"]["bedrock_cost_usd"], 0.0)
        self.assertEqual(len(bedrock.calls), 1)
        # Verify maxTokens was explicitly set (Bedrock best practice)
        self.assertIn("maxTokens", bedrock.calls[0]["inferenceConfig"])

        # Second identical call: cache HIT -> zero Bedrock calls, $0 cost
        resp2 = handler(
            _http_event("POST", "/analyze", {"sample_id": "sarek", "monthly_runs": 100}),
            storage=self.storage,
            bedrock_client=bedrock,
        )
        self.assertEqual(resp2["statusCode"], 200)
        data2 = json.loads(resp2["body"])
        self.assertEqual(data2["finops_transparency"]["cache_status"], "HIT")
        self.assertEqual(data2["finops_transparency"]["bedrock_cost_usd"], 0.0)
        self.assertEqual(len(bedrock.calls), 1)

        # History endpoint lists recent audits
        hist_resp = handler(_http_event("GET", "/history"), storage=self.storage)
        self.assertEqual(hist_resp["statusCode"], 200)
        hist_data = json.loads(hist_resp["body"])
        self.assertGreaterEqual(hist_data["count"], 1)

        # Detail endpoint retrieves full report from S3
        analysis_id = data1["analysis_id"]
        detail_resp = handler(
            _http_event(
                "GET",
                f"/history/{analysis_id}",
                path_params={"id": analysis_id},
            ),
            storage=self.storage,
        )
        self.assertEqual(detail_resp["statusCode"], 200)
        detail_data = json.loads(detail_resp["body"])
        self.assertEqual(detail_data["analysis_id"], analysis_id)
        self.assertIn("optimized_config", detail_data)

    def test_bedrock_throttling_graceful_fallback(self) -> None:
        throttled_bedrock = FakeBedrockClient(fail_with_throttle=True)
        resp = handler(
            _http_event("POST", "/analyze", {"sample_id": "rnaseq"}),
            storage=self.storage,
            bedrock_client=throttled_bedrock,
        )
        self.assertEqual(resp["statusCode"], 200)
        data = json.loads(resp["body"])
        self.assertEqual(data["finops_transparency"]["bedrock_status"], "FALLBACK")
        self.assertEqual(data["finops_transparency"]["error_code"], "ThrottlingException")
        self.assertIn("executive_summary", data["ai_diagnosis"])
        # Fallback responses must NOT be cached so future LIVE Bedrock calls succeed
        self.assertIsNone(self.storage.get_cached_analysis(data["content_hash"]))

    def test_bedrock_cost_calculation(self) -> None:
        cost = calculate_bedrock_cost_usd(1000, 1000)
        self.assertAlmostEqual(cost, 0.0003, places=6)

    def test_invalid_payload_returns_400(self) -> None:
        resp = handler(
            _http_event("POST", "/analyze", {"monthly_runs": 10}),
            storage=self.storage,
        )
        self.assertEqual(resp["statusCode"], 400)

    def test_delete_and_clear_history(self) -> None:
        bedrock = FakeBedrockClient()
        r1 = handler(
            _http_event("POST", "/analyze", {"sample_id": "sarek"}),
            storage=self.storage,
            bedrock_client=bedrock,
        )
        r2 = handler(
            _http_event("POST", "/analyze", {"sample_id": "rnaseq"}),
            storage=self.storage,
            bedrock_client=bedrock,
        )
        # Duplicate run of rnaseq creates a second AUDIT row with same analysis_id
        handler(
            _http_event("POST", "/analyze", {"sample_id": "rnaseq"}),
            storage=self.storage,
            bedrock_client=bedrock,
        )
        id1 = json.loads(r1["body"])["analysis_id"]
        id2 = json.loads(r2["body"])["analysis_id"]
        ts2 = json.loads(r2["body"])["generated_at"]

        del_one = handler(
            _http_event("DELETE", f"/history/{id1}", path_params={"id": id1}),
            storage=self.storage,
        )
        self.assertEqual(del_one["statusCode"], 200)
        self.assertTrue(json.loads(del_one["body"])["deleted"])

        hist_after_one = json.loads(
            handler(_http_event("GET", "/history"), storage=self.storage)["body"]
        )
        self.assertEqual(hist_after_one["count"], 2)
        self.assertEqual(hist_after_one["items"][0]["analysis_id"], id2)

        # Delete only ONE specific timestamped copy of rnaseq
        del_ts2 = handler(
            {
                **_http_event("DELETE", f"/history/{id2}", path_params={"id": id2}),
                "queryStringParameters": {"generated_at": ts2},
            },
            storage=self.storage,
        )
        self.assertEqual(del_ts2["statusCode"], 200)
        hist_after_ts2 = json.loads(
            handler(_http_event("GET", "/history"), storage=self.storage)["body"]
        )
        self.assertEqual(hist_after_ts2["count"], 1)

        clear_resp = handler(_http_event("DELETE", "/history"), storage=self.storage)
        self.assertEqual(clear_resp["statusCode"], 200)
        self.assertEqual(json.loads(clear_resp["body"])["deleted"], 1)

        hist_after_clear = json.loads(
            handler(_http_event("GET", "/history"), storage=self.storage)["body"]
        )
        self.assertEqual(hist_after_clear["count"], 0)


if __name__ == "__main__":
    unittest.main()
