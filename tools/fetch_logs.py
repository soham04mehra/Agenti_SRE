import json
import logging
from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from config import LOGS_DIR

logger = logging.getLogger(__name__)


def read_all_log_entries(service_name: str) -> list[dict]:
    """Read every valid JSON log line for a service with 1-based line numbers."""
    log_file = LOGS_DIR / f"{service_name}.log"
    if not log_file.exists():
        return []

    entries: list[dict] = []
    skipped = 0

    with open(log_file, "r", encoding="utf-8") as f:
        for line_num, raw_line in enumerate(f, start=1):
            text = raw_line.strip()
            if not text:
                continue
            try:
                entry = json.loads(text)
            except json.JSONDecodeError:
                skipped += 1
                continue
            if isinstance(entry, dict):
                entry["line_number"] = line_num
                entries.append(entry)

    if skipped > 0:
        logger.warning("Skipped %d unparseable log lines in %s", skipped, log_file)
    return entries


def read_logs_in_window(
    service_name: str,
    start_time: str | None = None,
    end_time: str | None = None,
) -> list[dict]:
    """Read all log entries within an optional ISO timestamp window, keeping line numbers."""
    entries = read_all_log_entries(service_name)
    if not start_time and not end_time:
        return entries
    filtered: list[dict] = []
    for entry in entries:
        ts = str(entry.get("timestamp", ""))
        if start_time and ts and ts < start_time:
            continue
        if end_time and ts and ts > end_time:
            continue
        filtered.append(entry)
    return filtered


def _matches_level(entry: dict, level_filter: str) -> bool:
    """Check whether a log entry matches the requested severity filter."""
    if not level_filter:
        return True
    upper = level_filter.upper()
    allowed = {"ERROR", "WARNING", "WARN"} if upper in ("ERROR", "WARN", "WARNING") else {upper}
    return str(entry.get("level", "")).upper() in allowed


def fetch_logs(service_name: str, level_filter: str = "ERROR", limit: int = 10) -> dict:
    """Read structured logs for a service and return both filtered and full entries."""
    log_file = LOGS_DIR / f"{service_name}.log"
    if not log_file.exists():
        return {
            "status": "not_found",
            "message": f"Log file for service '{service_name}' not found at {log_file}",
            "logs": [],
            "all_entries": [],
        }

    all_entries = read_all_log_entries(service_name)
    matching_logs = [entry for entry in all_entries if _matches_level(entry, level_filter)]

    return {
        "status": "success",
        "service": service_name,
        "citation": str(log_file),
        "total_matched": len(matching_logs),
        "logs": matching_logs[-limit:],
        "all_entries": all_entries,
    }
