"""Parsers for Nextflow trace.txt, nextflow.config, and .nextflow.log."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from typing import Optional

_MEMORY_RE = re.compile(
    r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([KMGT]?i?B)?\s*$", re.IGNORECASE
)
_DURATION_TOKEN_RE = re.compile(
    r"([0-9]+(?:\.[0-9]+)?)\s*(ms|d|h|m|s)", re.IGNORECASE
)
_PERCENT_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*%?\s*$")

_MEMORY_MULTIPLIERS_GB = {
    None: 1.0 / (1024**3),  # raw bytes
    "B": 1.0 / (1024**3),
    "KB": 1.0 / (1024**2),
    "KIB": 1.0 / (1024**2),
    "MB": 1.0 / 1024.0,
    "MIB": 1.0 / 1024.0,
    "GB": 1.0,
    "GIB": 1.0,
    "TB": 1024.0,
    "TIB": 1024.0,
}


@dataclass
class TraceTask:
    """Single task row parsed from Nextflow trace.txt."""

    task_id: str
    name: str
    process_name: str
    full_process_name: str
    tag: str
    status: str
    exit_code: Optional[int]
    duration_sec: float
    realtime_sec: float
    cpu_pct: Optional[float]
    peak_rss_gb: Optional[float]
    peak_vmem_gb: Optional[float]
    requested_cpus: Optional[int]
    requested_memory_gb: Optional[float]
    attempt: int = 1
    native_id: str = ""
    hash_id: str = ""


@dataclass
class ConfigProcessRule:
    """Resource directives extracted from nextflow.config for a process selector."""

    selector: str
    cpus: Optional[int] = None
    memory_gb: Optional[float] = None
    time_sec: Optional[float] = None
    error_strategy: Optional[str] = None


@dataclass
class LogDiagnostic:
    """Diagnostic signal extracted from .nextflow.log."""

    oom_detected: bool = False
    timeout_detected: bool = False
    failed_processes: list[str] = field(default_factory=list)
    error_snippets: list[str] = field(default_factory=list)


def parse_memory_gb(value: Optional[str]) -> Optional[float]:
    """Parse Nextflow memory string (e.g., '16 GB', '512 MB', '1.5 GiB') into GB."""
    if value is None:
        return None
    text = value.strip()
    if not text or text in {"-", "N/A", "null", "None"}:
        return None
    # Handle Nextflow dot notation like "16.GB"
    text = re.sub(r"\.(?=[KMGT]?i?B\b)", " ", text, flags=re.IGNORECASE)
    match = _MEMORY_RE.match(text)
    if not match:
        return None
    amount = float(match.group(1))
    unit = match.group(2).upper() if match.group(2) else None
    multiplier = _MEMORY_MULTIPLIERS_GB.get(unit)
    if multiplier is None:
        return None
    return round(amount * multiplier, 6)


def parse_duration_seconds(value: Optional[str]) -> float:
    """Parse Nextflow duration string (e.g., '1h 23m 5s', '500ms', '12.4s') into seconds."""
    if value is None:
        return 0.0
    text = value.strip()
    if not text or text in {"-", "N/A", "null", "None"}:
        return 0.0
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", text):
        # Raw milliseconds when unit is omitted in trace
        return round(float(text) / 1000.0, 3)

    total_sec = 0.0
    for amount_str, unit in _DURATION_TOKEN_RE.findall(text):
        amount = float(amount_str)
        u = unit.lower()
        if u == "d":
            total_sec += amount * 86400.0
        elif u == "h":
            total_sec += amount * 3600.0
        elif u == "m":
            total_sec += amount * 60.0
        elif u == "s":
            total_sec += amount
        elif u == "ms":
            total_sec += amount / 1000.0
    return round(total_sec, 3)


def parse_percent(value: Optional[str]) -> Optional[float]:
    """Parse percentage string (e.g., '185.4%') into float."""
    if value is None:
        return None
    text = value.strip()
    if not text or text in {"-", "N/A", "null", "None"}:
        return None
    match = _PERCENT_RE.match(text)
    if not match:
        return None
    return float(match.group(1))


def parse_int(value: Optional[str]) -> Optional[int]:
    """Parse optional integer string."""
    if value is None:
        return None
    text = value.strip()
    if not text or text in {"-", "N/A", "null", "None"}:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def split_process_and_tag(raw_name: str) -> tuple[str, str, str]:
    """Extract (short_process_name, full_process_name, sample_tag) from trace 'name'."""
    text = (raw_name or "UNKNOWN").strip()
    tag = ""
    if text.endswith(")") and "(" in text:
        idx = text.rfind("(")
        tag = text[idx + 1 : -1].strip()
        full_proc = text[:idx].strip()
    else:
        full_proc = text
    short_proc = full_proc.split(":")[-1].strip() if ":" in full_proc else full_proc
    return short_proc or "UNKNOWN", full_proc or "UNKNOWN", tag


def parse_trace(trace_content: str) -> list[TraceTask]:
    """Parse Nextflow tab-separated trace.txt content into a list of TraceTask objects."""
    if not trace_content or not trace_content.strip():
        raise ValueError("trace.txt content is empty.")

    cleaned = trace_content.lstrip("\ufeff")
    lines = [ln for ln in cleaned.splitlines() if ln.strip()]
    if len(lines) < 2:
        raise ValueError("trace.txt must contain a header row and at least one task row.")

    # Support tab-separated (standard Nextflow), comma/semicolon CSV, or whitespace fallback
    header_line = lines[0]
    if "\t" in header_line:
        delimiter: Optional[str] = "\t"
    elif "," in header_line:
        delimiter = ","
    elif ";" in header_line:
        delimiter = ";"
    else:
        delimiter = None

    if delimiter is not None:
        reader = csv.DictReader(io.StringIO("\n".join(lines)), delimiter=delimiter)
        rows = list(reader)
        headers = reader.fieldnames or []
    else:
        headers = lines[0].split()
        rows = []
        for ln in lines[1:]:
            parts = ln.split()
            if len(parts) >= len(headers):
                rows.append(dict(zip(headers, parts)))

    normalized_headers = {h.strip().lower(): h for h in headers if h}
    if "name" not in normalized_headers and "process" not in normalized_headers:
        raise ValueError(
            "Invalid trace.txt header: missing required 'name' or 'process' column."
        )

    def get_col(row: dict, *candidates: str) -> Optional[str]:
        for c in candidates:
            orig_key = normalized_headers.get(c.lower())
            if orig_key and orig_key in row:
                return row[orig_key]
        return None

    tasks: list[TraceTask] = []
    for idx, row in enumerate(rows, start=1):
        raw_name = get_col(row, "name", "process") or f"TASK_{idx}"
        short_proc, full_proc, tag = split_process_and_tag(raw_name)

        duration_sec = parse_duration_seconds(get_col(row, "duration"))
        realtime_sec = parse_duration_seconds(get_col(row, "realtime"))
        if realtime_sec <= 0.0 and duration_sec > 0.0:
            realtime_sec = duration_sec

        peak_rss_gb = parse_memory_gb(get_col(row, "peak_rss", "rss"))
        peak_vmem_gb = parse_memory_gb(get_col(row, "peak_vmem", "vmem"))
        req_mem_gb = parse_memory_gb(get_col(row, "memory"))
        req_cpus = parse_int(get_col(row, "cpus"))
        exit_code = parse_int(get_col(row, "exit"))
        attempt = parse_int(get_col(row, "attempt")) or 1

        tasks.append(
            TraceTask(
                task_id=(get_col(row, "task_id") or str(idx)).strip(),
                name=raw_name.strip(),
                process_name=short_proc,
                full_process_name=full_proc,
                tag=tag,
                status=(get_col(row, "status") or "UNKNOWN").strip().upper(),
                exit_code=exit_code,
                duration_sec=duration_sec,
                realtime_sec=realtime_sec,
                cpu_pct=parse_percent(get_col(row, "%cpu", "pcpu")),
                peak_rss_gb=peak_rss_gb,
                peak_vmem_gb=peak_vmem_gb,
                requested_cpus=req_cpus,
                requested_memory_gb=req_mem_gb,
                attempt=attempt,
                native_id=(get_col(row, "native_id") or "").strip(),
                hash_id=(get_col(row, "hash") or "").strip(),
            )
        )

    if not tasks:
        raise ValueError("No task rows found in trace.txt.")
    return tasks


def _iter_with_name_blocks(config_content: str) -> list[tuple[str, str]]:
    """Extract (selector, block_body) for withName blocks supporting nested { } closures."""
    header_re = re.compile(
        r"withName\s*:\s*(?:['\"/]([^'\"/]+)['\"/]|([A-Za-z0-9_.*:|()\-]+))\s*\{",
    )
    blocks: list[tuple[str, str]] = []
    pos = 0
    length = len(config_content)
    while pos < length:
        match = header_re.search(config_content, pos)
        if not match:
            break
        selector = (match.group(1) or match.group(2) or "").strip()
        brace_start = match.end() - 1
        depth = 0
        idx = brace_start
        while idx < length:
            ch = config_content[idx]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    body = config_content[brace_start + 1 : idx]
                    blocks.append((selector, body))
                    pos = idx + 1
                    break
            idx += 1
        else:
            break
    return blocks


def parse_nextflow_config(config_content: Optional[str]) -> dict[str, ConfigProcessRule]:
    """Extract process resource directives (withName blocks and defaults) from nextflow.config."""
    if not config_content or not config_content.strip():
        return {}

    rules: dict[str, ConfigProcessRule] = {}

    for selector, body in _iter_with_name_blocks(config_content):
        clean_sel = selector.split(":")[-1].lstrip(")?").strip()
        cpus_m = re.search(
            r"\bcpus\s*=\s*(?:\{\s*(?:check_max\(\s*)?)?([0-9]+)",
            body,
        )
        mem_m = re.search(
            r"\bmemory\s*=\s*(?:\{[^}]*?)?['\"]?([0-9]+(?:\.[0-9]+)?(?:\s*|\.)[KMGT]?i?B)['\"]?",
            body,
            re.IGNORECASE,
        )
        time_m = re.search(
            r"\btime\s*=\s*(?:\{[^}]*?)?['\"]?([0-9]+(?:\.[0-9]+)?\s*(?:ms|d|h|m|s)(?:\s+[0-9]+(?:\.[0-9]+)?\s*(?:ms|d|h|m|s))*)['\"]?",
            body,
            re.IGNORECASE,
        )
        err_m = re.search(r"\berrorStrategy\s*=\s*['\"]([^'\"]+)['\"]", body)
        rules[clean_sel] = ConfigProcessRule(
            selector=clean_sel,
            cpus=int(cpus_m.group(1)) if cpus_m else None,
            memory_gb=parse_memory_gb(mem_m.group(1)) if mem_m else None,
            time_sec=parse_duration_seconds(time_m.group(1)) if time_m else None,
            error_strategy=err_m.group(1) if err_m else None,
        )

    return rules


def parse_nextflow_log(log_content: Optional[str]) -> LogDiagnostic:
    """Extract OOM, timeout, and process failure signals from .nextflow.log."""
    diag = LogDiagnostic()
    if not log_content or not log_content.strip():
        return diag

    for line in log_content.splitlines():
        lower = line.lower()
        if (
            "exit status: 137" in lower
            or "exit status 137" in lower
            or "out of memory" in lower
            or "oom-kill" in lower
            or "memory limit exceeded" in lower
        ):
            diag.oom_detected = True
            diag.error_snippets.append(line.strip()[:240])
        elif "exit status: 140" in lower or "exit status 140" in lower or "timed out" in lower:
            diag.timeout_detected = True
            diag.error_snippets.append(line.strip()[:240])

        proc_m = re.search(r"Process\s+`([^`]+)`\s+terminated", line)
        if proc_m:
            proc_name = proc_m.group(1).split("(")[0].split(":")[-1].strip()
            if proc_name not in diag.failed_processes:
                diag.failed_processes.append(proc_name)

    diag.error_snippets = diag.error_snippets[:10]
    return diag
