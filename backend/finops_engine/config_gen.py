"""Deterministic generator for optimized Nextflow configuration files."""

from __future__ import annotations

from typing import Any


def format_nextflow_memory(memory_gb: float) -> str:
    """Format memory in GB into clean Nextflow memory literal (e.g., '512.MB', '4.GB')."""
    if memory_gb < 1.0:
        mb = max(256, int(round(memory_gb * 1024 / 128) * 128))
        return f"{mb}.MB"
    if abs(memory_gb - round(memory_gb)) < 0.05:
        return f"{int(round(memory_gb))}.GB"
    return f"{round(memory_gb, 1)}.GB"


def generate_optimized_config(
    processes: list[dict[str, Any]],
    pipeline_name: str = "nextflow-pipeline",
    safety_margin_pct: int = 25,
    prefer_spot: bool = True,
    prefer_graviton: bool = True,
) -> str:
    """Generate a ready-to-use optimized nextflow.config from analyzed process metrics."""
    lines: list[str] = [
        "// =============================================================================",
        f"// BioOps FinOps — Optimized Nextflow Configuration ({pipeline_name})",
        f"// Safety Margin: +{safety_margin_pct}% | Spot: {prefer_spot} | Graviton (ARM64): {prefer_graviton}",
        "// Generated deterministically from actual execution trace metrics",
        "// =============================================================================",
        "",
        "process {",
        "    // Dynamic retry on OOM (137), Timeout (140), or Spot interruption (143)",
        "    errorStrategy = { task.exitStatus in [143, 137, 104, 134, 139, 140] ? 'retry' : 'finish' }",
        "    maxRetries    = 3",
        "",
    ]

    if prefer_spot:
        lines.extend(
            [
                "    // AWS Batch / EC2 Spot cost-optimization hint",
                "    queue = 'spot-compute-queue'",
                "",
            ]
        )

    for proc in processes:
        proc_name = proc["process_name"]
        rec_cpus = proc["recommended_cpus"]
        rec_mem_str = format_nextflow_memory(proc["recommended_memory_gb"])
        status = proc["status"]
        inst_type = proc["recommended_instance"]["instance_type"]
        arch = proc["recommended_instance"]["arch"]

        lines.append(f"    // Status: {status} | Recommended EC2: {inst_type} ({arch})")
        lines.append(f"    withName: '.*:{proc_name}' {{")
        lines.append(f"        cpus   = {{ {rec_cpus} * task.attempt }}")
        lines.append(
            f"        memory = {{ {rec_mem_str} * task.attempt }}"
        )
        if status == "OOM_FAILED":
            lines.append("        // Scaled up automatically to prevent exit 137 (OOM)")
        if status == "SPOT_CANDIDATE" and prefer_spot:
            lines.append("        // Short-lived task: safe for AWS EC2 Spot instances")
        lines.append("    }")
        lines.append("")

    lines.append("}")

    if prefer_graviton:
        lines.extend(
            [
                "",
                "aws {",
                "    region = 'us-east-2'",
                "    batch {",
                "        // Prefer ARM64/Graviton3 (c7g/m7g/r7g) where container images support multi-arch",
                "        volumes = '/tmp'",
                "    }",
                "}",
            ]
        )

    lines.append("")
    return "\n".join(lines)
