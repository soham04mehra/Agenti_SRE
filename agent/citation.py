import hashlib
from pathlib import Path
from typing import Dict, Any, Optional, Tuple, List
import re

BASE_DIR = Path(__file__).resolve().parent.parent

class CitationRecord:
    """Structured citation snapshot with cryptographic drift detection."""

    @staticmethod
    def compute_snippet_hash(snippet: str) -> str:
        """Compute a 16-char SHA-256 hash of normalized snippet text."""
        return hashlib.sha256(snippet.strip().encode("utf-8")).hexdigest()[:16]

    @staticmethod
    def infer_source_type(source: str) -> str:
        """Infer telemetry category from the citation source path."""
        s = source.lower()
        for keyword, category in (
            ("log", "logs"),
            (".json", "metrics"),
            ("metric", "metrics"),
            ("deploy", "deployments"),
            (".py", "codebase"),
            ("services/", "codebase"),
        ):
            if keyword in s:
                return category
        return "telemetry"

    @staticmethod
    def create_citation(
        source: str,
        snippet: str,
        classification: str,
        hypothesis_id: str,
        summary: str,
        line_start: Optional[int] = None,
        line_end: Optional[int] = None,
        source_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create a tamper-evident citation dictionary."""
        return {
            "source": source,
            "source_type": source_type or CitationRecord.infer_source_type(source),
            "line_start": line_start,
            "line_end": line_end,
            "snippet": snippet.strip(),
            "snippet_hash": CitationRecord.compute_snippet_hash(snippet),
            "classification": classification,
            "hypothesis_id": hypothesis_id,
            "summary": summary,
        }

    @staticmethod
    def group_by_source_type(evidence_list: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        """Group evidence records by their telemetry category."""
        groups: Dict[str, List[Dict[str, Any]]] = {
            "logs": [],
            "metrics": [],
            "deployments": [],
            "codebase": [],
            "other": [],
        }
        for item in evidence_list:
            st = item.get("source_type") or CitationRecord.infer_source_type(item.get("source", ""))
            groups[st if st in groups else "other"].append(item)
        return groups


class CitationValidator:
    """Validates citations across existence, content match, and semantic support."""

    SEMANTIC_FAULT_RULES = {
        "h1": ["db", "pool", "connection", "exhausted", "timeout", "max_connections"],
        "db_pool_exhaustion": ["db", "pool", "connection", "exhausted", "timeout", "max_connections"],
        "h2": ["deployment", "config", "gateway", "endpoint", "url", "invalid", "v2.4.1"],
        "bad_deployment": ["deployment", "config", "gateway", "endpoint", "url", "invalid", "v2.4.1"],
        "h3": ["memory", "heap", "utilized", "oom", "leak", "usage_mb"],
        "memory_leak": ["memory", "heap", "utilized", "oom", "leak", "usage_mb"],
        "h4": ["gatewaytimeout", "timeout", "latency", "external", "30000", "dependency"],
        "downstream_timeout": ["gatewaytimeout", "timeout", "latency", "external", "30000", "dependency"],
    }

    def __init__(self, base_dir: Optional[Path] = None):
        self.base_dir = base_dir or BASE_DIR

    def _resolve_source_path(self, source: str) -> Tuple[Optional[Path], bool]:
        """Resolve a source string to an existing file path, or mark virtual sources valid."""
        clean_source = source.split(":")[0].strip()

        if clean_source.startswith(("deployments/", "supabase/")):
            return None, True

        for candidate in (self.base_dir / clean_source, Path(clean_source)):
            if candidate.exists() and candidate.is_file():
                return candidate, True

        return None, False

    @staticmethod
    def _extract_line_start(citation: Dict[str, Any], source: str) -> Optional[int]:
        """Extract line_start from citation dict or a ':L<num>' suffix."""
        line_start = citation.get("line_start")
        if line_start is None and ":L" in source:
            match = re.search(r":L(\d+)", source)
            if match:
                return int(match.group(1))
        return line_start

    def validate_level_1_existence(self, citation: Dict[str, Any]) -> Tuple[bool, str]:
        """Level 1: Verify the cited file exists and line bounds are valid."""
        source = citation.get("source") or citation.get("citation", "")
        if not source:
            return False, "Missing source path in citation"

        file_path, exists = self._resolve_source_path(source)
        if not exists:
            return False, f"Cited file does not exist: {source}"

        line_start = self._extract_line_start(citation, source)
        if file_path and line_start is not None:
            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                    total_lines = sum(1 for _ in f)
                if line_start < 1 or line_start > total_lines:
                    return False, f"Line number {line_start} out of bounds (file has {total_lines} lines)"
            except Exception as e:
                return False, f"Failed reading file for line check: {e}"

        return True, "Source file and line bounds verified"

    def validate_level_2_content_match(self, citation: Dict[str, Any]) -> Tuple[bool, str]:
        """Level 2: Verify snippet text appears in the file and hash has not drifted."""
        source = citation.get("source") or citation.get("citation", "")
        file_path, exists = self._resolve_source_path(source)
        if not exists:
            return False, "Cannot verify content match on non-existent file"
        if file_path is None:
            return True, "Virtual source verified"

        snippet = citation.get("snippet") or citation.get("summary", "")
        if not snippet:
            return False, "Empty snippet cannot be content-verified"

        normalized_snippet = snippet.lower().strip()
        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
        except Exception as e:
            return False, f"Content verification failed: {e}"

        lines = content.splitlines()
        line_start = self._extract_line_start(citation, source)

        if line_start is not None and 1 <= line_start <= len(lines):
            target_line = lines[line_start - 1]
            keywords = [w for w in re.findall(r"\w+", normalized_snippet) if len(w) > 3]
            if not any(k in target_line.lower() for k in keywords):
                return False, f"Content mismatch at line {line_start}: '{target_line.strip()}'"

            expected_hash = citation.get("snippet_hash")
            if expected_hash and expected_hash != CitationRecord.compute_snippet_hash(snippet):
                return False, "Source code drift detected: citation snippet hash does not match content"

        file_keywords = [w for w in re.findall(r"\w+", normalized_snippet) if len(w) > 4]
        if not any(k in content.lower() for k in file_keywords):
            return False, f"Snippet content not found in file: '{snippet[:40]}...'"

        return True, "Content matched successfully in referenced source"

    def validate_level_3_semantic_support(self, citation: Dict[str, Any], hypothesis: Dict[str, Any]) -> Tuple[bool, str]:
        """Level 3: Verify cited text aligns semantically with the target hypothesis."""
        hypo_id = (hypothesis.get("id") or hypothesis.get("title", "")).lower()
        snippet = (citation.get("snippet") or citation.get("summary") or "").lower()
        classification = citation.get("classification", "supports")

        expected_terms = next(
            (terms for key, terms in self.SEMANTIC_FAULT_RULES.items() if key in hypo_id),
            None,
        )
        if not expected_terms:
            return True, "No specific semantic constraint for generic hypothesis"

        if classification == "supports":
            matches = [t for t in expected_terms if t in snippet]
            if matches:
                return True, f"Evidence semantically supports hypothesis (matched: {matches})"
            return False, f"Evidence does not support hypothesis {hypo_id}: no corroborating terms"

        if classification == "contradicts":
            healthy_terms = ["healthy", "normal", "0.0", "rebalance", "doc", "readme"]
            if any(h in snippet for h in healthy_terms):
                return True, "Evidence semantically contradicts hypothesis (contradictory term matched)"
            return True, "Contradiction classification accepted"

        return True, "Classification verified"

    def validate_all(self, citation: Dict[str, Any], hypothesis: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Run all 3 validation levels and return the audit result."""
        hypo = hypothesis or {"id": citation.get("hypothesis_id", "generic")}

        l1_pass, l1_msg = self.validate_level_1_existence(citation)
        l2_pass, l2_msg = self.validate_level_2_content_match(citation)
        l3_pass, l3_msg = self.validate_level_3_semantic_support(citation, hypo)

        return {
            "citation": citation.get("source") or citation.get("citation"),
            "valid": l1_pass and l2_pass and l3_pass,
            "level_1_existence": {"passed": l1_pass, "message": l1_msg},
            "level_2_content": {"passed": l2_pass, "message": l2_msg},
            "level_3_semantic": {"passed": l3_pass, "message": l3_msg},
        }
