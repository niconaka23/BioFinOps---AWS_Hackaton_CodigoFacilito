"""Deterministic FinOps analyzer producing the clean JSON contract for BioOps FinOps."""

from __future__ import annotations

import hashlib
import math
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Optional

from .config_gen import generate_optimized_config
from .parser import (
    ConfigProcessRule,
    TraceTask,
    parse_nextflow_config,
    parse_nextflow_log,
    parse_trace,
)
from .pricing import AWS_REGION, compute_task_cost_usd, select_best_instance

CONTRACT_SCHEMA_VERSION = "1.0.0"

_CPU_TIERS = (1, 2, 4, 8, 16, 32, 64)


def _round_cpus(raw_cpus: float) -> int:
    target = max(1.0, raw_cpus)
    for tier in _CPU_TIERS:
        if tier >= target:
            return tier
    return 64


def _round_memory_gb(raw_gb: float) -> float:
    if raw_gb <= 0.5:
        return 0.5
    if raw_gb <= 1.0:
        return 1.0
    if raw_gb <= 2.0:
        return 2.0
    if raw_gb <= 4.0:
        return round(math.ceil(raw_gb * 2) / 2, 1)
    if raw_gb <= 16.0:
        return float(math.ceil(raw_gb))
    # Round up to nearest even GB for larger allocations
    return float(math.ceil(raw_gb / 2.0) * 2)


def _compute_content_hash(
    trace_content: str,
    config_content: str,
    log_content: str,
    safety_margin_pct: int,
    monthly_runs: int,
    prefer_spot: bool,
    prefer_graviton: bool,
) -> str:
    payload = "|".join(
        [
            trace_content.strip(),
            config_content.strip(),
            log_content.strip(),
            str(safety_margin_pct),
            str(monthly_runs),
            str(prefer_spot),
            str(prefer_graviton),
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def analyze_pipeline(
    trace_content: str,
    config_content: Optional[str] = None,
    log_content: Optional[str] = None,
    pipeline_name: str = "nextflow-pipeline",
    safety_margin_pct: int = 25,
    monthly_runs: int = 100,
    prefer_spot: bool = True,
    prefer_graviton: bool = True,
) -> dict[str, Any]:
    """Analyze Nextflow execution artifacts and return the clean FinOps JSON contract."""
    if safety_margin_pct < 0 or safety_margin_pct > 200:
        raise ValueError("safety_margin_pct must be between 0 and 200.")
    if monthly_runs < 1 or monthly_runs > 100_000:
        raise ValueError("monthly_runs must be between 1 and 100000.")

    tasks = parse_trace(trace_content)
    config_rules: dict[str, ConfigProcessRule] = parse_nextflow_config(config_content)
    log_diag = parse_nextflow_log(log_content)

    content_hash = _compute_content_hash(
        trace_content=trace_content,
        config_content=config_content or "",
        log_content=log_content or "",
        safety_margin_pct=safety_margin_pct,
        monthly_runs=monthly_runs,
        prefer_spot=prefer_spot,
        prefer_graviton=prefer_graviton,
    )

    grouped: dict[str, list[TraceTask]] = defaultdict(list)
    for t in tasks:
        grouped[t.process_name].append(t)

    process_summaries: list[dict[str, Any]] = []
    oom_alerts: list[dict[str, Any]] = []

    total_current_usd = 0.0
    total_rightsized_ondemand_usd = 0.0
    total_optimized_usd = 0.0

    total_runtime_sec = 0.0
    total_req_ram_gb_hr = 0.0
    total_used_ram_gb_hr = 0.0
    total_req_cpu_hr = 0.0
    total_used_cpu_hr = 0.0

    completed_tasks = 0
    failed_tasks = 0
    oom_failures = 0
    timeout_failures = 0
    overprovisioned_processes = 0

    margin_factor = 1.0 + (safety_margin_pct / 100.0)

    for proc_name, proc_tasks in grouped.items():
        rule = config_rules.get(proc_name)

        req_cpus_list: list[int] = []
        req_mem_list: list[float] = []
        peak_rss_list: list[float] = []
        cpu_pct_list: list[float] = []
        runtimes: list[float] = []

        proc_completed = 0
        proc_failed = 0
        proc_oom = 0
        proc_timeout = 0

        for task in proc_tasks:
            rt = max(1.0, task.realtime_sec or task.duration_sec)
            runtimes.append(rt)

            # Determine requested CPUs & RAM
            if task.requested_cpus is not None:
                r_cpus = task.requested_cpus
            elif rule and rule.cpus is not None:
                r_cpus = rule.cpus
            elif task.cpu_pct is not None and task.cpu_pct > 0:
                r_cpus = max(2, _round_cpus((task.cpu_pct / 100.0) * 1.5))
            else:
                r_cpus = 2
            if task.requested_memory_gb is not None:
                r_mem = task.requested_memory_gb
            elif rule and rule.memory_gb is not None:
                r_mem = rule.memory_gb
            elif task.peak_rss_gb is not None:
                r_mem = max(2.0, _round_memory_gb(task.peak_rss_gb * 1.5))
            else:
                r_mem = 8.0

            req_cpus_list.append(r_cpus)
            req_mem_list.append(r_mem)

            if task.peak_rss_gb is not None:
                peak_rss_list.append(task.peak_rss_gb)
            if task.cpu_pct is not None:
                cpu_pct_list.append(task.cpu_pct)

            is_oom = task.exit_code == 137 or (
                task.status == "FAILED"
                and proc_name in log_diag.failed_processes
                and log_diag.oom_detected
            )
            is_timeout = task.exit_code == 140

            if task.status in {"COMPLETED", "CACHED"}:
                proc_completed += 1
            else:
                proc_failed += 1

            if is_oom:
                proc_oom += 1
                rec_oom_mem = _round_memory_gb(
                    max(r_mem, task.peak_rss_gb or r_mem) * (1.5 + safety_margin_pct / 100.0)
                )
                oom_alerts.append(
                    {
                        "process_name": proc_name,
                        "task_id": task.task_id,
                        "tag": task.tag,
                        "exit_code": task.exit_code or 137,
                        "requested_memory_gb": round(r_mem, 2),
                        "peak_rss_gb": round(task.peak_rss_gb, 2)
                        if task.peak_rss_gb is not None
                        else None,
                        "recommended_memory_gb": rec_oom_mem,
                        "severity": "CRITICAL",
                        "message": (
                            f"Process {proc_name} ({task.tag or task.task_id}) failed with OOM "
                            f"(exit {task.exit_code or 137}). Increase memory from {r_mem:.1f} GB to {rec_oom_mem:.1f} GB."
                        ),
                    }
                )
            elif is_timeout:
                proc_timeout += 1

        avg_req_cpus = float(max(req_cpus_list))
        avg_req_mem_gb = round(max(req_mem_list), 2)
        max_peak_rss_gb = round(max(peak_rss_list), 3) if peak_rss_list else round(avg_req_mem_gb * 0.5, 3)
        avg_peak_rss_gb = round(sum(peak_rss_list) / len(peak_rss_list), 3) if peak_rss_list else max_peak_rss_gb
        max_cpu_pct = round(max(cpu_pct_list), 1) if cpu_pct_list else round(avg_req_cpus * 50.0, 1)
        avg_cpu_pct = round(sum(cpu_pct_list) / len(cpu_pct_list), 1) if cpu_pct_list else max_cpu_pct

        ram_eff_pct = round(min(100.0, (max_peak_rss_gb / avg_req_mem_gb) * 100.0), 1) if avg_req_mem_gb > 0 else 0.0
        cpu_eff_pct = round(min(100.0, (avg_cpu_pct / (avg_req_cpus * 100.0)) * 100.0), 1) if avg_req_cpus > 0 else 0.0

        # Determine recommended CPUs and RAM
        req_cpus_int = max(1, int(round(avg_req_cpus)))
        if proc_oom > 0:
            rec_mem_gb = _round_memory_gb(max(avg_req_mem_gb, max_peak_rss_gb) * (1.5 + safety_margin_pct / 100.0))
            rec_cpus = _round_cpus(avg_req_cpus)
            status = "OOM_FAILED"
        elif proc_timeout > 0:
            rec_mem_gb = _round_memory_gb(max_peak_rss_gb * margin_factor)
            rec_cpus = _round_cpus(max(avg_req_cpus, (max_cpu_pct / 100.0) * margin_factor))
            status = "TIMEOUT_FAILED"
        else:
            rec_mem_gb = _round_memory_gb(max(0.5, max_peak_rss_gb) * margin_factor)
            rec_cpus = min(
                req_cpus_int,
                _round_cpus(max(1.0, (max_cpu_pct / 100.0) * 1.15)),
            )
            if ram_eff_pct < 55.0 or cpu_eff_pct < 45.0:
                status = "OVERPROVISIONED"
                overprovisioned_processes += 1
            elif max(runtimes) <= 7200.0:
                status = "SPOT_CANDIDATE"
            else:
                status = "OK"

        # Cost computation per task
        current_inst = select_best_instance(
            int(math.ceil(avg_req_cpus)), avg_req_mem_gb, arch="x86_64", use_spot=False
        )
        rightsized_ondemand_inst = select_best_instance(
            rec_cpus, rec_mem_gb, arch="x86_64", use_spot=False
        )
        target_arch = "arm64" if prefer_graviton else "x86_64"
        spot_eligible = prefer_spot and max(runtimes) <= 14400.0
        optimized_inst = select_best_instance(
            rec_cpus, rec_mem_gb, arch=target_arch, use_spot=spot_eligible
        )

        proc_current_usd = sum(compute_task_cost_usd(rt, current_inst, use_spot=False) for rt in runtimes)
        proc_rightsized_usd = sum(
            compute_task_cost_usd(rt, rightsized_ondemand_inst, use_spot=False) for rt in runtimes
        )
        proc_optimized_usd = sum(
            compute_task_cost_usd(rt, optimized_inst, use_spot=spot_eligible) for rt in runtimes
        )

        total_current_usd += proc_current_usd
        total_rightsized_ondemand_usd += proc_rightsized_usd
        total_optimized_usd += proc_optimized_usd

        proc_runtime_sec = sum(runtimes)
        total_runtime_sec += proc_runtime_sec
        for rt, rc, rm in zip(runtimes, req_cpus_list, req_mem_list):
            hrs = rt / 3600.0
            total_req_ram_gb_hr += rm * hrs
            total_req_cpu_hr += rc * hrs
        for rt in runtimes:
            hrs = rt / 3600.0
            total_used_ram_gb_hr += avg_peak_rss_gb * hrs
            total_used_cpu_hr += (avg_cpu_pct / 100.0) * hrs

        completed_tasks += proc_completed
        failed_tasks += proc_failed
        oom_failures += proc_oom
        timeout_failures += proc_timeout

        process_summaries.append(
            {
                "process_name": proc_name,
                "task_count": len(proc_tasks),
                "completed_count": proc_completed,
                "failed_count": proc_failed,
                "oom_count": proc_oom,
                "timeout_count": proc_timeout,
                "status": status,
                "requested_cpus": int(round(avg_req_cpus)),
                "requested_memory_gb": avg_req_mem_gb,
                "max_peak_rss_gb": max_peak_rss_gb,
                "avg_peak_rss_gb": avg_peak_rss_gb,
                "max_cpu_pct": max_cpu_pct,
                "avg_cpu_pct": avg_cpu_pct,
                "ram_efficiency_pct": ram_eff_pct,
                "cpu_efficiency_pct": cpu_eff_pct,
                "recommended_cpus": rec_cpus,
                "recommended_memory_gb": rec_mem_gb,
                "total_runtime_sec": round(proc_runtime_sec, 1),
                "current_cost_usd": round(proc_current_usd, 4),
                "rightsized_ondemand_usd": round(proc_rightsized_usd, 4),
                "optimized_cost_usd": round(proc_optimized_usd, 4),
                "current_instance": current_inst.instance_type,
                "recommended_instance": {
                    "instance_type": optimized_inst.instance_type,
                    "arch": optimized_inst.arch,
                    "vcpus": optimized_inst.vcpus,
                    "memory_gb": optimized_inst.memory_gb,
                    "spot_enabled": spot_eligible,
                    "hourly_usd": optimized_inst.spot_usd_hr
                    if spot_eligible
                    else optimized_inst.on_demand_usd_hr,
                },
            }
        )

    # Sort processes by current cost descending so biggest FinOps opportunities appear first
    process_summaries.sort(key=lambda p: p["current_cost_usd"], reverse=True)

    current_run_usd = round(total_current_usd, 4)
    rightsized_run_usd = round(total_rightsized_ondemand_usd, 4)
    optimized_run_usd = round(total_optimized_usd, 4)
    savings_per_run_usd = round(max(0.0, current_run_usd - optimized_run_usd), 4)
    savings_pct = (
        round((savings_per_run_usd / current_run_usd) * 100.0, 1)
        if current_run_usd > 0
        else 0.0
    )

    current_monthly_usd = round(current_run_usd * monthly_runs, 2)
    optimized_monthly_usd = round(optimized_run_usd * monthly_runs, 2)
    monthly_savings_usd = round(max(0.0, current_monthly_usd - optimized_monthly_usd), 2)
    annual_savings_usd = round(monthly_savings_usd * 12, 2)

    ram_util_pct = (
        round(min(100.0, (total_used_ram_gb_hr / total_req_ram_gb_hr) * 100.0), 1)
        if total_req_ram_gb_hr > 0
        else 0.0
    )
    cpu_util_pct = (
        round(min(100.0, (total_used_cpu_hr / total_req_cpu_hr) * 100.0), 1)
        if total_req_cpu_hr > 0
        else 0.0
    )

    optimized_config_text = generate_optimized_config(
        processes=process_summaries,
        pipeline_name=pipeline_name,
        safety_margin_pct=safety_margin_pct,
        prefer_spot=prefer_spot,
        prefer_graviton=prefer_graviton,
    )

    return {
        "schema_version": CONTRACT_SCHEMA_VERSION,
        "analysis_id": f"finops-{content_hash[:12]}",
        "content_hash": content_hash,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "pipeline_name": pipeline_name,
        "region": AWS_REGION,
        "parameters": {
            "safety_margin_pct": safety_margin_pct,
            "monthly_runs": monthly_runs,
            "prefer_spot": prefer_spot,
            "prefer_graviton": prefer_graviton,
        },
        "metrics": {
            "total_tasks": len(tasks),
            "total_processes": len(process_summaries),
            "completed_tasks": completed_tasks,
            "failed_tasks": failed_tasks,
            "oom_failures": oom_failures,
            "timeout_failures": timeout_failures,
            "overprovisioned_processes": overprovisioned_processes,
            "total_runtime_hours": round(total_runtime_sec / 3600.0, 2),
            "ram_utilization_pct": ram_util_pct,
            "cpu_utilization_pct": cpu_util_pct,
        },
        "oom_alerts": oom_alerts,
        "savings_usd": {
            "current_run_usd": current_run_usd,
            "rightsized_ondemand_run_usd": rightsized_run_usd,
            "optimized_run_usd": optimized_run_usd,
            "savings_per_run_usd": savings_per_run_usd,
            "savings_pct": savings_pct,
            "monthly_runs": monthly_runs,
            "current_monthly_usd": current_monthly_usd,
            "optimized_monthly_usd": optimized_monthly_usd,
            "monthly_savings_usd": monthly_savings_usd,
            "annual_savings_usd": annual_savings_usd,
        },
        "processes": process_summaries,
        "optimized_config": {
            "filename": "nextflow.config",
            "process_rules_count": len(process_summaries),
            "content": optimized_config_text,
        },
        "bedrock_prompt_context": {
            "pipeline_name": pipeline_name,
            "region": AWS_REGION,
            "savings_pct": savings_pct,
            "monthly_savings_usd": monthly_savings_usd,
            "oom_alerts_count": len(oom_alerts),
            "top_processes": [
                {
                    "process_name": p["process_name"],
                    "status": p["status"],
                    "req_mem_gb": p["requested_memory_gb"],
                    "peak_rss_gb": p["max_peak_rss_gb"],
                    "rec_mem_gb": p["recommended_memory_gb"],
                    "current_usd": p["current_cost_usd"],
                    "optimized_usd": p["optimized_cost_usd"],
                }
                for p in process_summaries[:6]
            ],
            "log_oom_detected": log_diag.oom_detected,
            "log_error_snippets": log_diag.error_snippets[:3],
        },
    }
