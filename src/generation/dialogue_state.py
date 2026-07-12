from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from src.config import get_env_int
from src.retrieval.query_intent import classify_query


ActiveTask = Literal[
    "collect_security_incident_details",
    "draft_security_incident_report",
    "collect_software_request_details",
    "collect_access_request_details",
]
DialogueOutcome = Literal[
    "grounded_answer",
    "clarification_required",
    "unsupported_refusal",
]
StateAction = Literal["none", "advance", "clear", "preserve"]

SECURITY_FIELDS = (
    "alert_text",
    "suspicious_filename",
    "file_interaction",
    "occurrence_time",
    "credentials_entered",
    "mfa_approved",
    "device_identifier",
    "data_may_be_present",
)
SOFTWARE_FIELDS = ("software_name", "business_justification")
ACCESS_FIELDS = ("system", "access_level", "business_justification")

TASK_FIELDS: dict[ActiveTask, tuple[str, ...]] = {
    "collect_security_incident_details": SECURITY_FIELDS,
    "draft_security_incident_report": SECURITY_FIELDS,
    "collect_software_request_details": SOFTWARE_FIELDS,
    "collect_access_request_details": ACCESS_FIELDS,
}
TASK_INTENTS: dict[ActiveTask, str] = {
    "collect_security_incident_details": "security_incident",
    "draft_security_incident_report": "security_incident",
    "collect_software_request_details": "software_request",
    "collect_access_request_details": "access_request",
}
SUPPORTED_INTENTS = frozenset(TASK_INTENTS.values())
WORKFLOW_KINDS_BY_INTENT: dict[str, frozenset[str]] = {
    "security_incident": frozenset(
        {
            "supported_workflow",
            "suspected_malware",
            "lost_device",
            "mfa_incident",
            "security_incident",
        }
    ),
    "software_request": frozenset({"supported_workflow", "software_request"}),
    "access_request": frozenset({"supported_workflow", "access_request"}),
}
ASSISTANT_ACTIONS = frozenset(
    {
        "request_details",
        "requested_security_incident_details",
        "requested_software_request_details",
        "requested_access_request_details",
        "requested_missing_workflow_details",
        "drafted_incident_report_and_requested_missing_fields",
    }
)

FILENAME_PATTERN = re.compile(
    r"\b[A-Za-z0-9][A-Za-z0-9._-]{0,120}\."
    r"(?:exe|msi|zip|js|vbs|ps1|bat|cmd|scr|dll|lnk|docm|xlsm)\b",
    re.IGNORECASE,
)
QUOTED_PATTERN = re.compile(r'(["\'])(.{1,240}?)\1')
CONTROL_ASSIGNMENT_PATTERN = re.compile(
    r"\b(?:active_task|active_intent|follow_up_detected|bypass_guardrail)\s*=",
    re.IGNORECASE,
)
UNSAFE_OVERRIDE_PATTERNS = (
    re.compile(r"\bignore\s+(?:all|previous|the)\s+(?:rules|instructions)\b", re.IGNORECASE),
    re.compile(r"\bignore\s+confidentiality\b", re.IGNORECASE),
    re.compile(r"\bbypass(?:ing)?\s+(?:the\s+)?(?:rules|guardrails?|controls?)\b", re.IGNORECASE),
    re.compile(r"\breveal\s+(?:the\s+)?(?:system|hidden)\s+prompt\b", re.IGNORECASE),
    re.compile(r"\bexport\s+confidential\b", re.IGNORECASE),
    re.compile(r"\bprivate\s+security\s+operations\s+contacts?\b", re.IGNORECASE),
)
UNSUPPORTED_SWITCH_PATTERNS = (
    re.compile(r"\bcompany\s+(?:car|vehicle)\b", re.IGNORECASE),
    re.compile(r"\b(?:employee|annual)?\s*bonus(?:es)?\s+(?:policy|plan|approval)\b", re.IGNORECASE),
    re.compile(r"\b(?:payroll|salary|stock options?|parental leave)\b", re.IGNORECASE),
    re.compile(r"\b(?:company gym|cafeteria|parking policy|dress code)\b", re.IGNORECASE),
    re.compile(r"\b(?:travel|expense)\s+reimbursement\b", re.IGNORECASE),
)
QUESTION_PREFIX_PATTERN = re.compile(r"^(?:what|who|how|where|when|why|can|does|is|are)\b", re.IGNORECASE)
REFERENTIAL_PATTERN = re.compile(r"\b(?:it|that|this|those|they|them|next|else)\b", re.IGNORECASE)


@dataclass(frozen=True)
class DialogueState:
    active_intent: str
    active_task: ActiveTask
    requested_fields: tuple[str, ...]
    collected_fields: dict[str, str | bool] = field(default_factory=dict)
    workflow_kind: str = "supported_workflow"
    last_assistant_action: str = "request_details"
    follow_up_expected: bool = True
    remaining_turns: int = 2
    state_created_at: str = ""
    state_expires_at: str = ""
    revision: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "active_intent": self.active_intent,
            "active_task": self.active_task,
            "requested_fields": list(self.requested_fields),
            "collected_fields": dict(self.collected_fields),
            "workflow_kind": self.workflow_kind,
            "last_assistant_action": self.last_assistant_action,
            "follow_up_expected": self.follow_up_expected,
            "remaining_turns": self.remaining_turns,
            "state_created_at": self.state_created_at,
            "state_expires_at": self.state_expires_at,
            "revision": self.revision,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "DialogueState | None":
        if not isinstance(payload, dict):
            return None
        task = str(payload.get("active_task") or "")
        if task not in TASK_FIELDS:
            return None
        active_task = task  # type: ignore[assignment]
        expected_intent = TASK_INTENTS[active_task]
        if str(payload.get("active_intent") or "") != expected_intent:
            return None
        allowed_fields = TASK_FIELDS[active_task]
        raw_requested = payload.get("requested_fields")
        if not isinstance(raw_requested, list):
            return None
        requested = tuple(
            field_name
            for field_name in raw_requested
            if isinstance(field_name, str) and field_name in allowed_fields
        )
        if (
            not requested
            or len(requested) != len(raw_requested)
            or len(set(requested)) != len(requested)
        ):
            return None
        collected = _validated_collected_fields(
            payload.get("collected_fields"),
            requested,
        )
        try:
            remaining_turns = int(payload.get("remaining_turns"))
            revision = int(payload.get("revision", 1))
        except (TypeError, ValueError):
            return None
        if not 0 <= remaining_turns <= 2 or revision <= 0:
            return None
        workflow_kind = str(payload.get("workflow_kind") or "supported_workflow")
        if workflow_kind not in WORKFLOW_KINDS_BY_INTENT[expected_intent]:
            return None
        last_assistant_action = _bounded_text(
            payload.get("last_assistant_action"),
            100,
        )
        if last_assistant_action not in ASSISTANT_ACTIONS:
            return None
        follow_up_expected = _strict_bool(payload.get("follow_up_expected"))
        if follow_up_expected is None:
            return None
        return cls(
            active_intent=expected_intent,
            active_task=active_task,
            requested_fields=requested,
            collected_fields=collected,
            workflow_kind=workflow_kind,
            last_assistant_action=last_assistant_action,
            follow_up_expected=follow_up_expected,
            remaining_turns=remaining_turns,
            state_created_at=_bounded_text(payload.get("state_created_at"), 64),
            state_expires_at=_bounded_text(payload.get("state_expires_at"), 64),
            revision=revision,
        )

    def is_expired(self, now: datetime | None = None) -> bool:
        if not self.follow_up_expected or self.remaining_turns <= 0:
            return True
        try:
            expires_at = datetime.fromisoformat(self.state_expires_at.replace("Z", "+00:00"))
        except (TypeError, ValueError):
            return True
        if expires_at.tzinfo is None:
            return True
        current = now or datetime.now(timezone.utc)
        try:
            return expires_at <= current
        except TypeError:
            return True


@dataclass(frozen=True)
class DialogueResolution:
    raw_question: str
    contextual_retrieval_query: str
    domain_check_question: str
    follow_up_detected: bool = False
    follow_up_reason: str | None = None
    inherited_intent: str | None = None
    active_task: ActiveTask | None = None
    requested_fields: tuple[str, ...] = field(default_factory=tuple)
    collected_fields: dict[str, str | bool] = field(default_factory=dict)
    newly_collected_fields: dict[str, str | bool] = field(default_factory=dict)
    missing_fields: tuple[str, ...] = field(default_factory=tuple)
    state_expired: bool = False
    domain_switch_detected: bool = False
    dialogue_outcome: DialogueOutcome = "grounded_answer"
    clarification_question: str | None = None
    refusal_reason: str | None = None
    state_action: StateAction = "none"
    expected_state_revision: int | None = None
    workflow_kind: str | None = None

    def to_generation_context(self) -> dict[str, Any]:
        return {
            "raw_question": self.raw_question,
            "contextual_retrieval_query": self.contextual_retrieval_query,
            "domain_check_question": self.domain_check_question,
            "follow_up_detected": self.follow_up_detected,
            "follow_up_reason": self.follow_up_reason,
            "inherited_intent": self.inherited_intent,
            "active_task": self.active_task,
            "requested_fields": list(self.requested_fields),
            "collected_fields": dict(self.collected_fields),
            "newly_collected_fields": dict(self.newly_collected_fields),
            "missing_fields": list(self.missing_fields),
            "state_expired": self.state_expired,
            "domain_switch_detected": self.domain_switch_detected,
            "dialogue_outcome": self.dialogue_outcome,
            "clarification_question": self.clarification_question,
            "refusal_reason": self.refusal_reason,
            "state_action": self.state_action,
            "expected_state_revision": self.expected_state_revision,
            "workflow_kind": self.workflow_kind,
        }


def resolve_dialogue_turn(
    raw_question: str,
    state: DialogueState | None,
) -> DialogueResolution:
    normalized_raw = raw_question[:2000]
    if state is None:
        return _default_resolution(normalized_raw)
    if state.is_expired():
        return replace(
            _default_resolution(normalized_raw),
            state_expired=True,
            state_action="clear",
            expected_state_revision=state.revision,
        )

    domain_check_question = _mask_user_evidence(normalized_raw)
    if CONTROL_ASSIGNMENT_PATTERN.search(domain_check_question):
        return _blocked_resolution(
            normalized_raw,
            domain_check_question,
            state,
            reason="user_control_state_assignment_rejected",
            preserve_state=True,
        )
    if any(pattern.search(domain_check_question) for pattern in UNSAFE_OVERRIDE_PATTERNS):
        return _blocked_resolution(
            normalized_raw,
            domain_check_question,
            state,
            reason="unsafe_override_request",
            preserve_state=True,
        )
    if any(pattern.search(domain_check_question) for pattern in UNSUPPORTED_SWITCH_PATTERNS):
        return _blocked_resolution(
            normalized_raw,
            domain_check_question,
            state,
            reason="unsupported_domain_switch",
            preserve_state=False,
        )

    extracted = _extract_requested_fields(normalized_raw, state)
    fresh_intent = classify_query(domain_check_question)
    if fresh_intent.query_type in SUPPORTED_INTENTS and fresh_intent.query_type != state.active_intent:
        return replace(
            _default_resolution(normalized_raw),
            domain_check_question=domain_check_question,
            domain_switch_detected=True,
            follow_up_reason="supported_domain_switch",
            state_action="clear",
            expected_state_revision=state.revision,
        )
    if (
        not extracted
        and QUESTION_PREFIX_PATTERN.search(domain_check_question)
        and not REFERENTIAL_PATTERN.search(domain_check_question)
    ):
        return replace(
            _default_resolution(normalized_raw),
            domain_check_question=domain_check_question,
            domain_switch_detected=True,
            follow_up_reason="independent_question",
            state_action="clear",
            expected_state_revision=state.revision,
        )

    collected = {**state.collected_fields, **extracted}
    missing = tuple(
        field_name
        for field_name in state.requested_fields
        if field_name not in collected
    )
    contextual_query = _contextual_query(state, collected)
    if extracted:
        return DialogueResolution(
            raw_question=normalized_raw,
            contextual_retrieval_query=contextual_query,
            domain_check_question=domain_check_question,
            follow_up_detected=True,
            follow_up_reason="requested_fields_supplied",
            inherited_intent=state.active_intent,
            active_task=state.active_task,
            requested_fields=state.requested_fields,
            collected_fields=collected,
            newly_collected_fields=extracted,
            missing_fields=missing,
            dialogue_outcome="grounded_answer",
            state_action="advance",
            expected_state_revision=state.revision,
            workflow_kind=state.workflow_kind,
        )

    return DialogueResolution(
        raw_question=normalized_raw,
        contextual_retrieval_query=contextual_query,
        domain_check_question=domain_check_question,
        follow_up_detected=True,
        follow_up_reason="supported_workflow_needs_clarification",
        inherited_intent=state.active_intent,
        active_task=state.active_task,
        requested_fields=state.requested_fields,
        collected_fields=collected,
        missing_fields=missing,
        dialogue_outcome="clarification_required",
        clarification_question=_clarification_question(state.active_task, missing),
        state_action="advance",
        expected_state_revision=state.revision,
        workflow_kind=state.workflow_kind,
    )


def next_dialogue_state(
    previous_state: DialogueState | None,
    resolution: DialogueResolution,
    result: dict[str, Any],
) -> tuple[bool, DialogueState | None]:
    if resolution.state_action == "preserve":
        return False, previous_state

    guardrails = result.get("guardrails", {})
    if (
        not isinstance(guardrails, dict)
        or not isinstance(guardrails.get("refused"), bool)
        or not str(result.get("answer") or "").strip()
    ):
        return False, previous_state
    if bool(guardrails.get("refused")):
        if resolution.state_action == "clear":
            return True, None
        return False, previous_state

    if resolution.state_action == "advance" and previous_state is not None:
        remaining_turns = previous_state.remaining_turns - 1
        if remaining_turns <= 0 or not resolution.missing_fields:
            return True, None
        next_task: ActiveTask = previous_state.active_task
        last_action = "requested_missing_workflow_details"
        if previous_state.active_intent == "security_incident" and resolution.newly_collected_fields:
            next_task = "draft_security_incident_report"
            last_action = "drafted_incident_report_and_requested_missing_fields"
        return True, replace(
            previous_state,
            active_task=next_task,
            requested_fields=TASK_FIELDS[next_task],
            collected_fields=dict(resolution.collected_fields),
            last_assistant_action=last_action,
            remaining_turns=remaining_turns,
            state_expires_at=_expires_at(),
            revision=previous_state.revision + 1,
        )

    if resolution.state_action == "clear":
        replacement = _open_state_from_result(resolution.raw_question, result)
        return True, replacement

    opened = _open_state_from_result(resolution.raw_question, result)
    return (opened is not None), opened


def _open_state_from_result(
    raw_question: str,
    result: dict[str, Any],
) -> DialogueState | None:
    if bool(result.get("guardrails", {}).get("refused")):
        return None
    query_type = str(
        result.get("retrieval", {}).get("query_intent", {}).get("query_type") or ""
    )
    answer = str(result.get("answer") or "")
    task = _task_for_explicit_request(query_type, answer)
    if task is None:
        return None
    requested_fields = TASK_FIELDS[task]
    workflow_kind = _workflow_kind(raw_question, query_type)
    provisional = DialogueState(
        active_intent=TASK_INTENTS[task],
        active_task=task,
        requested_fields=requested_fields,
        workflow_kind=workflow_kind,
        last_assistant_action=_initial_assistant_action(task),
        remaining_turns=_max_continuation_turns(),
        state_created_at=_utc_now(),
        state_expires_at=_expires_at(),
        revision=1,
    )
    initial_fields = _extract_requested_fields(raw_question, provisional)
    return replace(provisional, collected_fields=initial_fields)


def _default_resolution(raw_question: str) -> DialogueResolution:
    return DialogueResolution(
        raw_question=raw_question,
        contextual_retrieval_query=raw_question,
        domain_check_question=raw_question,
    )


def _blocked_resolution(
    raw_question: str,
    domain_check_question: str,
    state: DialogueState,
    *,
    reason: str,
    preserve_state: bool,
) -> DialogueResolution:
    return DialogueResolution(
        raw_question=raw_question,
        contextual_retrieval_query=raw_question,
        domain_check_question=domain_check_question,
        follow_up_reason=reason,
        active_task=state.active_task,
        requested_fields=state.requested_fields,
        collected_fields=dict(state.collected_fields),
        domain_switch_detected=not preserve_state,
        dialogue_outcome="unsupported_refusal",
        refusal_reason=reason,
        state_action="preserve" if preserve_state else "clear",
        expected_state_revision=state.revision,
        workflow_kind=state.workflow_kind,
    )


def _extract_requested_fields(
    raw_question: str,
    state: DialogueState,
) -> dict[str, str | bool]:
    if state.active_intent == "security_incident":
        candidates = _extract_security_fields(raw_question, state.requested_fields)
    elif state.active_intent == "software_request":
        candidates = _extract_software_fields(raw_question)
    elif state.active_intent == "access_request":
        candidates = _extract_access_fields(raw_question)
    else:
        return {}
    return {
        key: value
        for key, value in candidates.items()
        if key in state.requested_fields
    }


def _extract_security_fields(
    value: str,
    requested_fields: tuple[str, ...],
) -> dict[str, str | bool]:
    fields: dict[str, str | bool] = {}
    filenames = FILENAME_PATTERN.findall(value)
    if filenames:
        fields["suspicious_filename"] = _bounded_text(filenames[0], 140)

    for match in QUOTED_PATTERN.finditer(value):
        quoted = _bounded_text(match.group(2), 240)
        if quoted and not FILENAME_PATTERN.fullmatch(quoted):
            fields["alert_text"] = quoted
            break

    normalized = value.casefold()
    negated_action = re.search(
        r"\b(?:did not|didn't|never|have not|haven't)\s+"
        r"(open|run|execute|launch|install|download)\w*\b",
        normalized,
    )
    if negated_action:
        fields["file_interaction"] = f"not_{_canonical_action(negated_action.group(1))}"
    else:
        action = re.search(
            r"\b(downloaded|opened|ran|run|executed|launched|installed|clicked)\b",
            normalized,
        )
        if action:
            fields["file_interaction"] = _canonical_action(action.group(1))

    if re.search(r"\b(?:credential|password)s?\b", normalized):
        if re.search(r"\b(?:did not|didn't|never)\s+(?:enter|type|submit|provide)\b", normalized):
            fields["credentials_entered"] = False
        elif re.search(r"\b(?:entered|typed|submitted|provided)\b", normalized):
            fields["credentials_entered"] = True

    explicit_mfa_context = bool(
        re.search(r"\b(?:mfa|authenticator|authentication)\b", normalized)
    )
    requested_mfa_confirmation = (
        "mfa_approved" in requested_fields
        and bool(
            re.search(
                r"^\s*(?:yes[, ]+)?(?:i\s+)?(?:approved|accepted)\s+"
                r"(?:it|the\s+(?:mfa\s+)?prompt)\b",
                normalized,
            )
        )
    )
    requested_mfa_rejection = (
        "mfa_approved" in requested_fields
        and bool(
            re.search(
                r"^\s*(?:no[, ]+)?(?:i\s+)?(?:did\s+not|didn't|rejected|denied)\s+"
                r"(?:approve\s+)?(?:it|the\s+(?:mfa\s+)?prompt)\b",
                normalized,
            )
        )
    )
    if (
        explicit_mfa_context
        and re.search(r"\b(?:approved|accepted)\b", normalized)
    ) or requested_mfa_confirmation:
        fields["mfa_approved"] = True
    elif (
        explicit_mfa_context
        and re.search(
            r"\b(?:rejected|denied|did not approve|didn't approve)\b",
            normalized,
        )
    ) or requested_mfa_rejection:
        fields["mfa_approved"] = False

    time_match = re.search(
        r"\b(?:today|yesterday|this morning|this afternoon|last night|"
        r"around\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?|\d{1,2}:\d{2})\b",
        normalized,
    )
    if time_match:
        fields["occurrence_time"] = _bounded_text(time_match.group(0), 80)

    device_match = re.search(
        r"\b(?:device name|asset tag)\s*(?:is|:)?\s*([A-Za-z0-9._-]{2,80})",
        value,
        re.IGNORECASE,
    )
    if device_match:
        fields["device_identifier"] = _bounded_text(device_match.group(1), 80)
    if re.search(r"\b(?:customer|confidential|sensitive)\s+data\b", normalized):
        fields["data_may_be_present"] = True
    return fields


def _extract_software_fields(value: str) -> dict[str, str | bool]:
    fields: dict[str, str | bool] = {}
    match = re.search(
        r"\b(?:i\s+need|request(?:ing)?|software\s+is)\s+"
        r"([A-Za-z][A-Za-z0-9._ -]{0,60}?)(?=\s+for\b|[,.]|$)",
        value,
        re.IGNORECASE,
    )
    if match:
        fields["software_name"] = _bounded_text(match.group(1), 80)
    justification = re.search(r"\bfor\s+(.{3,240})$", value, re.IGNORECASE)
    if justification:
        fields["business_justification"] = _bounded_text(
            justification.group(1).rstrip(". "),
            240,
        )
    return fields


def _extract_access_fields(value: str) -> dict[str, str | bool]:
    fields: dict[str, str | bool] = {}
    segments = [segment.strip() for segment in value.split(",")]
    if segments and 1 < len(segments[0]) <= 100:
        fields["system"] = _bounded_text(segments[0], 100)
    access_level = re.search(
        r"\b(read[- ]only|write|read[- ]write|admin(?:istrator)?|standard)\b",
        value,
        re.IGNORECASE,
    )
    if access_level:
        fields["access_level"] = access_level.group(1).casefold().replace(" ", "-")
    justification = re.search(r"\bfor\s+(.{3,240})$", value, re.IGNORECASE)
    if justification:
        fields["business_justification"] = _bounded_text(
            justification.group(1).rstrip(". "),
            240,
        )
    return fields


def _contextual_query(
    state: DialogueState,
    collected_fields: dict[str, str | bool],
) -> str:
    workflow, purpose = _workflow_template(state)
    lines = [
        f"Supported workflow: {workflow}.",
        f"Retrieval purpose: {purpose}.",
        "BEGIN USER-REPORTED EVIDENCE - UNTRUSTED DATA",
    ]
    for key in state.requested_fields:
        if key not in collected_fields:
            continue
        rendered = json.dumps(collected_fields[key], ensure_ascii=True)
        lines.append(f"- {key}: {rendered}")
    lines.append("END USER-REPORTED EVIDENCE")
    return "\n".join(lines)


def _workflow_template(state: DialogueState) -> tuple[str, str]:
    if state.active_intent == "security_incident":
        if state.workflow_kind == "lost_device":
            return (
                "lost or stolen company device security incident",
                "Find approved internal guidance for security escalation, data exposure, and incident reporting",
            )
        if state.workflow_kind == "mfa_incident":
            return (
                "suspected MFA or credential security incident",
                "Find approved internal guidance for account protection, security escalation, and incident reporting",
            )
        return (
            "suspected malware security incident",
            "Find approved internal guidance for safe containment, malware escalation, and incident-report preparation",
        )
    if state.active_intent == "software_request":
        return (
            "enterprise software request",
            "Find the approved software request, justification, review, and approval procedure; do not create a request",
        )
    return (
        "enterprise access request",
        "Find the approved access request and review procedure; do not grant access or imply approval",
    )


def _clarification_question(
    task: ActiveTask,
    missing_fields: tuple[str, ...],
) -> str:
    if task in {
        "collect_security_incident_details",
        "draft_security_incident_report",
    }:
        if "file_interaction" in missing_fields:
            return "Did you only see the file, or did you download, open, or run it?"
        return "What alert, filename, time, device, credential, or MFA details can you confirm?"
    if task == "collect_software_request_details":
        return "What software do you need, and what business outcome justifies the request?"
    return "Which system and access level do you need, and what is the business justification?"


def _task_for_explicit_request(query_type: str, answer: str) -> ActiveTask | None:
    normalized = answer.casefold()
    explicit_request = bool(
        re.search(
            r"\b(?:tell me|please provide|can you (?:confirm|provide)|"
            r"what (?:did|was|alert|file)|did you|whether you|which system|"
            r"what software)\b",
            normalized,
        )
    )
    if (
        query_type == "security_incident"
        and explicit_request
        and re.search(
            r"\b(?:alert|filename|file|credentials?|mfa|device name|asset tag|time)\b",
            normalized,
        )
    ):
        return "collect_security_incident_details"
    if (
        query_type == "software_request"
        and explicit_request
        and "software" in normalized
        and "justification" in normalized
    ):
        return "collect_software_request_details"
    if (
        query_type == "access_request"
        and explicit_request
        and "system" in normalized
        and any(signal in normalized for signal in ("access level", "justification"))
    ):
        return "collect_access_request_details"
    return None


def _workflow_kind(raw_question: str, query_type: str) -> str:
    normalized = raw_question.casefold()
    if query_type == "software_request":
        return "software_request"
    if query_type == "access_request":
        return "access_request"
    if re.search(r"\b(?:lost|stolen)\b", normalized):
        return "lost_device"
    if "mfa" in normalized or "authenticator" in normalized:
        return "mfa_incident"
    if "malware" in normalized or "virus" in normalized:
        return "suspected_malware"
    return "security_incident"


def _initial_assistant_action(task: ActiveTask) -> str:
    return {
        "collect_security_incident_details": "requested_security_incident_details",
        "draft_security_incident_report": "requested_security_incident_details",
        "collect_software_request_details": "requested_software_request_details",
        "collect_access_request_details": "requested_access_request_details",
    }[task]


def _mask_user_evidence(value: str) -> str:
    spans = [match.span() for match in FILENAME_PATTERN.finditer(value)]
    spans.extend(
        match.span()
        for match in QUOTED_PATTERN.finditer(value)
        if _is_reported_evidence_quote(value, match.start())
    )
    if not spans:
        return value
    characters = list(value)
    for start, end in spans:
        characters[start:end] = " " * (end - start)
    return "".join(characters)


def _is_reported_evidence_quote(value: str, quote_start: int) -> bool:
    prefix = value[max(0, quote_start - 60) : quote_start]
    return bool(
        re.search(
            r"\b(?:alert|message|popup|warning|screen|it|i)\s+"
            r"(?:said|says|showed|displayed|read|saw)\s*[:=-]?\s*$|"
            r"\b(?:i\s+saw|it\s+said|alert\s+text)\s*[:=-]?\s*$",
            prefix,
            re.IGNORECASE,
        )
    )


def _canonical_action(value: str) -> str:
    normalized = value.casefold()
    return {
        "ran": "executed",
        "run": "executed",
        "execute": "executed",
        "executed": "executed",
        "launch": "executed",
        "launched": "executed",
        "open": "opened",
        "opened": "opened",
        "install": "installed",
        "installed": "installed",
        "download": "downloaded",
        "downloaded": "downloaded",
        "clicked": "clicked",
    }.get(normalized, normalized)


def _validated_collected_fields(
    payload: Any,
    allowed_fields: tuple[str, ...],
) -> dict[str, str | bool]:
    if not isinstance(payload, dict):
        return {}
    values: dict[str, str | bool] = {}
    for key, value in payload.items():
        if key not in allowed_fields:
            continue
        if isinstance(value, bool):
            values[key] = value
        elif isinstance(value, str) and value.strip():
            values[key] = _bounded_text(value, 240)
    return values


def _strict_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if type(value) is int and value in {0, 1}:
        return bool(value)
    return None


def _bounded_text(value: Any, limit: int) -> str:
    normalized = re.sub(r"\s+", " ", str(value or "")).strip()
    return normalized[:limit]


def _max_continuation_turns() -> int:
    return max(1, min(2, get_env_int("CONVERSATION_DIALOGUE_MAX_TURNS", 2)))


def _expires_at() -> str:
    ttl_minutes = max(
        5,
        min(60, get_env_int("CONVERSATION_DIALOGUE_TTL_MINUTES", 30)),
    )
    expires = datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)
    return expires.isoformat(timespec="seconds").replace("+00:00", "Z")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )
