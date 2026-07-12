from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config import PROJECT_ROOT


IDENTITY_FIELDS = (
    "chunk_id",
    "content_hash",
    "page_start",
    "page_end",
    "doc_id",
    "source",
    "source_url",
    "title",
    "text",
)

SUBTOPIC_FALLBACKS = {
    "access_management": "access_management_general",
    "access_request": "access_request_general",
    "data_classification": "data_classification_general",
    "incident_response": "incident_response_general",
    "it_onboarding": "it_onboarding_general",
    "it_service_catalog": "it_service_catalog_general",
    "mfa_authentication": "mfa_authentication_general",
    "phishing": "phishing_general",
    "ransomware": "ransomware_general",
    "remote_access_vpn_byod": "remote_access_general",
    "security_escalation": "security_escalation_general",
    "service_desk_sla": "service_desk_sla_general",
    "software_request": "software_request_general",
}

SUBTOPIC_RULES: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "security_escalation": (
        ("phishing_clicked_link", ("phishing", "clicked link", "suspicious link")),
        ("credential_compromise", ("credential", "password compromised", "account compromise")),
        ("suspicious_mfa", ("suspicious mfa", "mfa prompt", "authenticator prompt")),
        ("malware_suspected", ("malware", "virus", "suspicious attachment")),
        ("ransomware_suspected", ("ransomware", "encrypted files")),
        ("lost_stolen_laptop", ("stolen laptop", "lost laptop", "laptop stolen")),
        ("lost_mobile_device", ("lost phone", "stolen phone", "lost mobile", "stolen mobile", "lost tablet")),
        ("accidental_data_sharing", ("accidental sharing", "shared confidential", "data sharing")),
        ("severity_escalation", ("severity", "p1", "p2", "priority", "escalation")),
        ("reporting_timeframes", ("report within", "timeframe", "within 15 minutes", "within one hour")),
        ("employee_instructions", ("employee instructions", "what employees should do", "do not")),
        ("security_contacts", ("contact", "security operations", "service desk", "hotline")),
    ),
    "phishing": (
        ("credential_phishing", ("credential", "password", "login", "sign in")),
        ("malware_based_phishing", ("malware", "attachment", "payload", "download")),
        ("phishing_mitigations", ("mitigation", "prevent", "avoid", "protect")),
        ("incident_response", ("incident response", "report", "respond", "reporting")),
        ("reporting", ("report", "forward", "contact", "notify")),
        ("resources", ("resources", "additional information", "links")),
    ),
    "ransomware": (
        ("prevention", ("prevent", "backup", "patch", "training")),
        ("detection", ("detect", "indicator", "alert", "suspicious")),
        ("response", ("respond", "contain", "isolate", "disconnect")),
        ("recovery", ("recover", "restore", "recovery", "backup")),
        ("reporting", ("report", "notify", "contact")),
        ("resources", ("resources", "references", "links")),
    ),
    "remote_access_vpn_byod": (
        ("vpn_remote_access", ("vpn", "remote access")),
        ("telework_security", ("telework", "remote work")),
        ("byod_security", ("byod", "bring your own")),
        ("mobile_device_security", ("mobile device", "smartphone", "tablet")),
        ("client_device_protection", ("client device", "endpoint", "antivirus", "patch")),
        ("data_protection", ("data protection", "encrypt", "confidential")),
    ),
    "mfa_authentication": (
        ("lost_authenticator", ("lost authenticator", "lost mfa", "lost device", "stolen device")),
        ("mfa_reset", ("reset", "re-enroll", "reenroll")),
        ("authenticator_management", ("authenticator", "token", "factor")),
        ("password_authentication", ("password", "memorized secret")),
        ("session_management", ("session", "reauthentication", "timeout")),
        ("identity_verification", ("identity proof", "identity verification", "verify identity")),
        ("authenticator_threats", ("threat", "phishing-resistant", "compromise")),
    ),
    "data_classification": (
        ("classification_levels", ("classification level", "levels", "classified")),
        ("confidential_data", ("confidential data", "confidential")),
        ("handling_guidelines", ("handling", "store", "transmit", "share")),
        ("public_data", ("public data", "public")),
        ("internal_data", ("internal data", "internal use")),
        ("highly_confidential_data", ("highly confidential", "restricted")),
    ),
    "access_management": (
        ("least_privilege", ("least privilege", "minimum access")),
        ("access_review", ("access review", "recertification", "review")),
        ("approval_workflow", ("approval", "approve", "workflow")),
        ("account_lifecycle", ("joiner", "mover", "leaver", "lifecycle", "offboarding")),
        ("privileged_access", ("privileged", "admin", "administrator")),
    ),
    "access_request": (
        ("manager_approval", ("manager approval", "line manager")),
        ("data_owner_approval", ("data owner", "system owner")),
        ("security_review", ("security review", "security operations")),
        ("privileged_access", ("privileged", "admin")),
        ("production_access", ("production access", "production system")),
        ("temporary_access", ("temporary", "expires", "time-bound")),
        ("emergency_access", ("emergency access", "break glass")),
        ("access_review", ("access review", "quarterly review")),
        ("offboarding", ("offboarding", "termination", "leaver")),
        ("request_workflow", ("request workflow", "submit", "request")),
    ),
    "software_request": (
        ("non_standard_software", ("non-standard software", "non standard software")),
        ("request_workflow", ("request workflow", "submit", "request")),
        ("approved_catalog", ("approved catalog", "approved software", "catalog")),
        ("manager_approval", ("manager approval", "line manager")),
        ("security_review", ("security review", "security assessment")),
        ("license_review", ("license", "licensing")),
        ("procurement_review", ("procurement", "vendor")),
        ("emergency_exception", ("emergency", "exception")),
        ("rejection_reasons", ("reject", "rejection")),
        ("status_lifecycle", ("status", "lifecycle")),
    ),
    "it_service_catalog": (
        ("p1_p2_priority", ("p1", "p2", "priority 1", "priority 2")),
        ("incident_priority", ("incident priority", "priority")),
        ("service_desk_channels", ("service desk", "portal", "email", "phone")),
        ("working_hours", ("working hours", "business hours", "support hours")),
        ("hardware_support", ("hardware", "laptop", "device")),
        ("account_support", ("account", "access")),
        ("vpn_support", ("vpn", "remote access")),
        ("mfa_support", ("mfa", "authenticator")),
        ("software_support", ("software", "application")),
        ("escalation_rules", ("escalation", "escalate")),
        ("request_required_information", ("required information", "provide")),
    ),
    "service_desk_sla": (
        ("incident_management", ("incident management", "incident")),
        ("priority_levels", ("priority", "p1", "p2", "p3", "p4")),
        ("response_targets", ("response target", "response time", "target")),
        ("support_hours", ("support hours", "business hours")),
        ("contact_information", ("contact", "email", "phone")),
    ),
    "it_onboarding": (
        ("new_employee_setup", ("new employee", "onboarding")),
        ("account_setup", ("account", "identity")),
        ("vpn_setup", ("vpn", "remote access")),
        ("communication_tools", ("teams", "email", "communication")),
        ("first_steps", ("first steps", "checklist", "day one")),
    ),
    "incident_response": (
        ("preparation", ("prepare", "preparation", "planning")),
        ("detection_analysis", ("detect", "analysis", "analyze", "event")),
        ("containment", ("contain", "isolate", "eradicate")),
        ("response", ("respond", "response", "incident response")),
        ("recovery", ("recover", "restore", "recovery")),
        ("communications", ("communication", "coordination", "stakeholder")),
        ("resources", ("resources", "supplemental content", "references")),
    ),
}


def enrich_chunk(chunk: dict[str, Any]) -> dict[str, Any]:
    enriched = dict(chunk)
    existing_subtopic = _clean_optional(enriched.get("subtopic"))
    assigned_subtopic = assign_subtopic(enriched)
    if existing_subtopic in (None, "", "general"):
        enriched["subtopic"] = assigned_subtopic
    elif existing_subtopic.endswith("_general") and assigned_subtopic != existing_subtopic:
        enriched["subtopic"] = assigned_subtopic
    else:
        enriched["subtopic"] = existing_subtopic

    chunk_type = assign_chunk_type(enriched)
    enriched["chunk_type"] = chunk_type
    enriched["retrieval_priority"] = assign_retrieval_priority(enriched, chunk_type)
    return enriched


def enrich_chunks(chunks: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return [enrich_chunk(chunk) for chunk in chunks]


def assign_subtopic(chunk: dict[str, Any]) -> str:
    topic = str(chunk.get("topic") or "").strip()
    haystack = _haystack(chunk)
    for subtopic, signals in SUBTOPIC_RULES.get(topic, ()):
        if _matches_any(haystack, signals):
            return subtopic
    return SUBTOPIC_FALLBACKS.get(topic, f"{topic}_general" if topic else "general")


def assign_chunk_type(chunk: dict[str, Any]) -> str:
    section = str(chunk.get("section") or "").casefold()
    text = str(chunk.get("text") or "")
    haystack = _haystack(chunk)

    if "table of contents" in section or "table of contents" in haystack:
        return "table_of_contents"
    if _matches_any(section, ("resources", "references", "additional resources")):
        return "resource_list"
    if _matches_any(haystack[:1500], ("revision history", "version history", "document history", "publication history")):
        return "version_history"
    if _matches_any(haystack[:2200], ("copyright", "disclaimer", "this publication is available free of charge")):
        return "front_matter"
    if _looks_like_request_form(text):
        return "form_template"
    if (
        "contact information" in haystack
        or "contact:" in haystack
        or ("service desk" in haystack and _matches_any(haystack, ("contact", "email", "phone")))
    ):
        return "contact_information"
    if _matches_any(haystack, ("resources", "references", "additional information", "links")) and _mostly_urls(haystack):
        return "resource_list"
    if _looks_like_procedure(haystack):
        return "procedure"
    if _matches_any(haystack, ("policy", "must", "shall", "required")):
        return "policy_content"
    if _matches_any(haystack, ("nist", "cisa", "standard", "guidance", "recommendation")):
        return "reference"
    return "content"


def assign_retrieval_priority(chunk: dict[str, Any], chunk_type: str | None = None) -> str:
    resolved_type = chunk_type or assign_chunk_type(chunk)
    if resolved_type in {"front_matter", "table_of_contents", "resource_list", "version_history"}:
        return "low"
    if resolved_type in {"procedure", "form_template", "contact_information"}:
        return "high"
    subtopic = str(chunk.get("subtopic") or "")
    if any(signal in subtopic for signal in ("priority", "escalation", "workflow", "approval", "review")):
        return "high"
    return "normal"


def build_enrichment_report(
    before_chunks: list[dict[str, Any]],
    after_chunks: list[dict[str, Any]],
    backup_path: Path,
) -> dict[str, Any]:
    before_subtopics = Counter(_clean_optional(chunk.get("subtopic")) for chunk in before_chunks)
    after_subtopics = Counter(_clean_optional(chunk.get("subtopic")) for chunk in after_chunks)
    changed_chunks_count = sum(
        1 for before, after in zip(before_chunks, after_chunks, strict=True) if before != after
    )
    return {
        "total_chunks": len(after_chunks),
        "chunks_with_subtopic_before": len(before_chunks) - before_subtopics[None],
        "chunks_with_subtopic_after": len(after_chunks) - after_subtopics[None],
        "subtopic_null_before": before_subtopics[None],
        "subtopic_null_after": after_subtopics[None],
        "subtopic_distribution": _counter_to_dict(
            Counter(str(chunk.get("subtopic") or "null") for chunk in after_chunks)
        ),
        "chunk_type_distribution": _counter_to_dict(
            Counter(str(chunk.get("chunk_type") or "null") for chunk in after_chunks)
        ),
        "retrieval_priority_distribution": _counter_to_dict(
            Counter(str(chunk.get("retrieval_priority") or "null") for chunk in after_chunks)
        ),
        "changed_chunks_count": changed_chunks_count,
        "unchanged_chunks_count": len(after_chunks) - changed_chunks_count,
        "backup_path": _report_path(backup_path),
        "generated_at": _utc_now(),
        "examples": _examples(before_chunks, after_chunks),
    }


def _report_path(path: Path) -> str:
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return f"external:{resolved.name}"


def render_enrichment_report(report: dict[str, Any]) -> str:
    lines = [
        "# Metadata Enrichment Report",
        "",
        "## Summary",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| total_chunks | {report['total_chunks']} |",
        f"| chunks_with_subtopic_before | {report['chunks_with_subtopic_before']} |",
        f"| chunks_with_subtopic_after | {report['chunks_with_subtopic_after']} |",
        f"| subtopic_null_before | {report['subtopic_null_before']} |",
        f"| subtopic_null_after | {report['subtopic_null_after']} |",
        f"| changed_chunks_count | {report['changed_chunks_count']} |",
        f"| unchanged_chunks_count | {report['unchanged_chunks_count']} |",
        "",
        f"- backup_path: `{report['backup_path']}`",
        f"- generated_at: `{report['generated_at']}`",
        "",
        "## Top Subtopics",
        "",
    ]
    for subtopic, count in list(report["subtopic_distribution"].items())[:20]:
        lines.append(f"- `{subtopic}`: {count}")

    lines.extend(
        [
            "",
            "## Chunk Types",
            "",
        ]
    )
    for chunk_type, count in report["chunk_type_distribution"].items():
        lines.append(f"- `{chunk_type}`: {count}")

    lines.extend(
        [
            "",
            "## Retrieval Priority",
            "",
        ]
    )
    for priority, count in report["retrieval_priority_distribution"].items():
        lines.append(f"- `{priority}`: {count}")

    lines.extend(
        [
            "",
            "## Remaining Null Subtopics",
            "",
            str(report["subtopic_null_after"]),
            "",
            "## Examples",
            "",
        ]
    )
    for example in report.get("examples", [])[:12]:
        lines.extend(
            [
                f"### `{example['chunk_id']}`",
                "",
                f"- topic: `{example['topic']}`",
                f"- subtopic_before: `{example['subtopic_before']}`",
                f"- subtopic_after: `{example['subtopic_after']}`",
                f"- chunk_type: `{example['chunk_type']}`",
                f"- retrieval_priority: `{example['retrieval_priority']}`",
                f"- section: {example['section']}",
                "",
            ]
        )

    lines.append(
        "Metadata enrichment complete. Re-run `python -m src.vectorstore.indexer` to update Qdrant payloads."
    )
    lines.append("")
    return "\n".join(lines)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                chunk = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_number} in {path}") from exc
            if not isinstance(chunk, dict):
                raise ValueError(f"Line {line_number} in {path} is not a JSON object")
            chunks.append(chunk)
    return chunks


def write_jsonl(chunks: Iterable[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(json.dumps(chunk, ensure_ascii=False, sort_keys=True))
            handle.write("\n")


def validate_identity_preserved(
    before_chunks: list[dict[str, Any]],
    after_chunks: list[dict[str, Any]],
) -> None:
    if len(before_chunks) != len(after_chunks):
        raise ValueError("Chunk count changed during enrichment")
    for index, (before, after) in enumerate(zip(before_chunks, after_chunks, strict=True), start=1):
        for field in IDENTITY_FIELDS:
            if before.get(field) != after.get(field):
                raise ValueError(
                    f"Enrichment changed preserved field {field!r} on chunk line {index}"
                )


def _haystack(chunk: dict[str, Any]) -> str:
    parts = [
        str(chunk.get("doc_id") or ""),
        str(chunk.get("topic") or ""),
        str(chunk.get("title") or ""),
        str(chunk.get("section") or ""),
        " ".join(str(item) for item in chunk.get("section_path") or []),
        str(chunk.get("text") or ""),
    ]
    return re.sub(r"\s+", " ", " ".join(parts)).casefold()


def _matches_any(value: str, signals: tuple[str, ...]) -> bool:
    return any(signal in value for signal in signals)


def _looks_like_request_form(text: str) -> bool:
    normalized = re.sub(r"\s+", " ", text).casefold()
    form_signals = ("request form", "required fields", "business justification", "requested access")
    return _matches_any(normalized, form_signals)


def _looks_like_procedure(haystack: str) -> bool:
    action_signals = (
        "step ",
        "submit",
        "request",
        "report",
        "notify",
        "escalate",
        "approve",
        "review",
        "must",
        "do not",
        "within",
    )
    return _matches_any(haystack, action_signals)


def _mostly_urls(text: str) -> bool:
    urls = re.findall(r"https?://\S+", text)
    if len(urls) < 3:
        return False
    return sum(len(url) for url in urls) >= max(120, int(len(text) * 0.10))


def _clean_optional(value: Any) -> str | None:
    if value in (None, ""):
        return None
    text = str(value).strip()
    return text or None


def _counter_to_dict(counter: Counter[str]) -> dict[str, int]:
    return dict(sorted(counter.items(), key=lambda item: (-item[1], item[0])))


def _examples(
    before_chunks: list[dict[str, Any]],
    after_chunks: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    seen_subtopics: set[str] = set()
    for before, after in zip(before_chunks, after_chunks, strict=True):
        subtopic = str(after.get("subtopic") or "")
        if subtopic in seen_subtopics:
            continue
        if before.get("subtopic") == after.get("subtopic"):
            continue
        selected.append(
            {
                "chunk_id": after.get("chunk_id"),
                "topic": after.get("topic"),
                "subtopic_before": before.get("subtopic"),
                "subtopic_after": after.get("subtopic"),
                "chunk_type": after.get("chunk_type"),
                "retrieval_priority": after.get("retrieval_priority"),
                "section": after.get("section"),
            }
        )
        seen_subtopics.add(subtopic)
        if len(selected) >= 12:
            break
    return selected


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
