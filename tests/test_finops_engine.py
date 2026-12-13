"""Unit tests for the BioOps FinOps deterministic engine and JSON contract."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
SAMPLES_DIR = PROJECT_ROOT / "samples"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from finops_engine.analyzer import CONTRACT_SCHEMA_VERSION, analyze_pipeline
from finops_engine.parser import (
    parse_duration_seconds,
    parse_memory_gb,
    parse_nextflow_config,
    parse_nextflow_log,
    parse_trace,
)
from finops_engine.pricing import select_best_instance


class TestParsers(unittest.TestCase):
    def test_parse_memory_gb(self) -> None:
        self.assertEqual(parse_memory_gb("16 GB"), 16.0)
        self.assertEqual(parse_memory_gb("512 MB"), 0.5)
        self.assertEqual(parse_memory_gb("1.5 GiB"), 1.5)
        self.assertEqual(parse_memory_gb("32.GB"), 32.0)
        self.assertIsNone(parse_memory_gb("-"))
        self.assertIsNone(parse_memory_gb(None))

    def test_parse_duration_seconds(self) -> None:
        self.assertEqual(parse_duration_seconds("1h 23m 5s"), 4985.0)
        self.assertEqual(parse_duration_seconds("45m 12s"), 2712.0)
        self.assertEqual(parse_duration_seconds("500ms"), 0.5)
        self.assertEqual(parse_duration_seconds("15000"), 15.0)
        self.assertEqual(parse_duration_seconds("-"), 0.0)

    def test_parse_nextflow_config_and_log(self) -> None:
        cfg = """
        process {
            withName: 'STAR_ALIGN' {
                cpus = 16
                memory = '64.GB'
            }
        }
        """
        rules = parse_nextflow_config(cfg)
        self.assertIn("STAR_ALIGN", rules)
        self.assertEqual(rules["STAR_ALIGN"].cpus, 16)
        self.assertEqual(rules["STAR_ALIGN"].memory_gb, 64.0)

        log_text = "ERROR ~ Error executing process > 'GATK4_HAPLOTYPECALLER (PATIENT_02)'\nCommand exit status: 137\nMemory limit exceeded"
        diag = parse_nextflow_log(log_text)
        self.assertTrue(diag.oom_detected)
        self.assertFalse(diag.timeout_detected)

    def test_parse_trace_errors(self) -> None:
        with self.assertRaises(ValueError):
            parse_trace("")
        with self.assertRaises(ValueError):
            parse_trace("task_id\tstatus\n1\tCOMPLETED\n")


class TestPricing(unittest.TestCase):
    def test_select_best_instance_graviton_cheaper(self) -> None:
        x86 = select_best_instance(4, 16.0, arch="x86_64", use_spot=False)
        arm = select_best_instance(4, 16.0, arch="arm64", use_spot=True)
        self.assertEqual(x86.arch, "x86_64")
        self.assertEqual(arm.arch, "arm64")
        self.assertLess(arm.spot_usd_hr, x86.on_demand_usd_hr)


class TestAnalyzerAndContract(unittest.TestCase):
    def _assert_valid_contract(self, result: dict) -> None:
        required_keys = {
            "schema_version",
            "analysis_id",
            "content_hash",
            "generated_at",
            "pipeline_name",
            "region",
            "parameters",
            "metrics",
            "oom_alerts",
            "savings_usd",
            "processes",
            "optimized_config",
            "bedrock_prompt_context",
        }
        self.assertTrue(required_keys.issubset(result.keys()))
        self.assertEqual(result["schema_version"], CONTRACT_SCHEMA_VERSION)
        self.assertEqual(result["region"], "us-east-2")
        # Ensure full JSON serializability
        dumped = json.dumps(result)
        self.assertIsInstance(dumped, str)

    def test_rnaseq_sample_overprovisioning(self) -> None:
        trace = (SAMPLES_DIR / "rnaseq_trace.txt").read_text(encoding="utf-8")
        res = analyze_pipeline(trace, pipeline_name="nf-core/rnaseq", monthly_runs=100)
        self._assert_valid_contract(res)
        self.assertEqual(res["metrics"]["oom_failures"], 0)
        self.assertGreater(res["savings_usd"]["savings_pct"], 50.0)
        self.assertGreater(res["savings_usd"]["monthly_savings_usd"], 0.0)
        self.assertIn("withName: '(.*:)?STAR_ALIGN'", res["optimized_config"]["content"])

    def test_sarek_sample_oom_detection(self) -> None:
        trace = (SAMPLES_DIR / "sarek_oom_trace.txt").read_text(encoding="utf-8")
        res = analyze_pipeline(trace, pipeline_name="nf-core/sarek", monthly_runs=50)
        self._assert_valid_contract(res)
        self.assertEqual(res["metrics"]["oom_failures"], 2)
        self.assertEqual(len(res["oom_alerts"]), 2)
        oom_procs = {a["process_name"] for a in res["oom_alerts"]}
        self.assertEqual(oom_procs, {"BWAMEM1_MEM", "GATK4_HAPLOTYPECALLER"})
        for alert in res["oom_alerts"]:
            self.assertGreater(alert["recommended_memory_gb"], alert["requested_memory_gb"])
        self.assertIn("errorStrategy", res["optimized_config"]["content"])

    def test_mag_sample_deterministic_hash(self) -> None:
        trace = (SAMPLES_DIR / "mag_trace.txt").read_text(encoding="utf-8")
        res1 = analyze_pipeline(trace, pipeline_name="nf-core/mag", safety_margin_pct=25)
        res2 = analyze_pipeline(trace, pipeline_name="nf-core/mag", safety_margin_pct=25)
        res3 = analyze_pipeline(trace, pipeline_name="nf-core/mag", safety_margin_pct=40)
        self._assert_valid_contract(res1)
        self.assertEqual(res1["content_hash"], res2["content_hash"])
        self.assertNotEqual(res1["content_hash"], res3["content_hash"])

    def test_invalid_parameters(self) -> None:
        trace = (SAMPLES_DIR / "rnaseq_trace.txt").read_text(encoding="utf-8")
        with self.assertRaises(ValueError):
            analyze_pipeline(trace, safety_margin_pct=300)
        with self.assertRaises(ValueError):
            analyze_pipeline(trace, monthly_runs=0)
        with self.assertRaises(ValueError):
            analyze_pipeline(trace, monthly_runs=200_000)

    def test_csv_bom_and_config_closure_roundtrip(self) -> None:
        csv_trace = (
            "\ufefftask_id,name,status,exit,realtime,%cpu,peak_rss\n"
            "1,NFCORE:BWA_MEM (S1),COMPLETED,0,45m,620%,5.8 GB\n"
            "2,NFCORE:FASTQC (S1),COMPLETED,0,3m,110%,600 MB\n"
        )
        res = analyze_pipeline(csv_trace, pipeline_name="csv-pipeline", monthly_runs=50)
        self._assert_valid_contract(res)
        self.assertGreater(res["savings_usd"]["savings_pct"], 40.0)
        from finops_engine.parser import parse_nextflow_config

        parsed = parse_nextflow_config(res["optimized_config"]["content"])
        self.assertIn("BWA_MEM", parsed)
        self.assertIsNotNone(parsed["BWA_MEM"].cpus)
        self.assertIsNotNone(parsed["BWA_MEM"].memory_gb)


if __name__ == "__main__":
    unittest.main()
