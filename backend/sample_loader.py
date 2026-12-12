"""Bundled nf-core sample trace loader for 1-click demos."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"

SAMPLE_CATALOG: list[dict[str, Any]] = [
    {
        "id": "sarek",
        "pipeline_name": "nf-core/sarek",
        "filename": "sarek_oom_trace.txt",
        "title": "Variant Calling con Fallos OOM (exit 137)",
        "description": "Pipeline genomico con 2 fallos criticos Out-Of-Memory en BWAMEM1_MEM y GATK4_HAPLOTYPECALLER mas procesos sobredimensionados.",
        "highlight": "2 OOM + ~75% ahorro",
    },
    {
        "id": "rnaseq",
        "pipeline_name": "nf-core/rnaseq",
        "filename": "rnaseq_trace.txt",
        "title": "RNA-Seq con Sobreaprovisionamiento Clasico",
        "description": "Ejecucion tipica de expresion genica donde STAR, Salmon y FastQC solicitan 3x-5x mas RAM y CPU de la usada.",
        "highlight": "~80% ahorro",
    },
    {
        "id": "mag",
        "pipeline_name": "nf-core/mag",
        "filename": "mag_trace.txt",
        "title": "Metagenomica Heterogenea (Spot + Graviton)",
        "description": "Ensamblaje MEGAHIT y clasificacion GTDB-Tk de alto consumo ideal para instancias ARM64 Graviton + Spot.",
        "highlight": "~79% ahorro",
    },
]

_SAMPLES_BY_ID = {item["id"]: item for item in SAMPLE_CATALOG}


def list_samples() -> list[dict[str, Any]]:
    """Return metadata for all bundled 1-click nf-core demo datasets."""
    return [dict(item) for item in SAMPLE_CATALOG]


def get_sample(sample_id: str) -> Optional[dict[str, Any]]:
    """Load trace content and metadata for a bundled sample ID."""
    meta = _SAMPLES_BY_ID.get(sample_id.strip().lower())
    if not meta:
        return None
    trace_path = SAMPLES_DIR / meta["filename"]
    if not trace_path.exists():
        # Fallback for local tests running from repository root
        alt_path = Path(__file__).resolve().parents[1] / "samples" / meta["filename"]
        trace_path = alt_path
    trace_content = trace_path.read_text(encoding="utf-8")
    return {
        **meta,
        "trace_content": trace_content,
    }
