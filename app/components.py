from __future__ import annotations

from collections.abc import MutableMapping
from typing import Any
from urllib.parse import quote

from app import api_client
from app.state import feedback_was_submitted, mark_feedback_submitted


def render_source_cards(
    base_url: str,
    citations: list[dict[str, Any]],
    *,
    debug_enabled: bool = False,
    debug_payload: dict[str, Any] | None = None,
) -> None:
    import streamlit as st

    if not citations:
        return

    st.caption("Sources")
    for citation in citations:
        citation_id = citation.get("citation_id", "?")
        title = citation.get("title") or "Untitled source"
        open_url = build_source_pdf_url(base_url, citation)
        with st.container(border=True):
            st.markdown(f"**[{citation_id}] {title}**")
            rows = [
                ("Source", citation.get("source")),
                ("Pages", _pages(citation)),
                ("Section", citation.get("section")),
                ("Confidentiality", citation.get("confidentiality")),
                ("Topic", _topic(citation)),
            ]
            for label, value in rows:
                if value:
                    st.caption(f"{label}: {value}")
            if open_url:
                st.link_button("Open PDF source", open_url)
                st.caption(
                    "PDF opens in a new browser tab. Page jump depends on browser PDF viewer support."
                )

    if debug_enabled and debug_payload:
        with st.expander("Retrieved chunks"):
            st.json(debug_payload)


def render_feedback_controls(
    base_url: str,
    state: MutableMapping[str, Any],
    ask_run_id: str | None,
    *,
    key_prefix: str,
    message: dict[str, Any] | None = None,
) -> None:
    import streamlit as st

    if not ask_run_id:
        return
    if bool((message or {}).get("feedback_submitted")) or feedback_was_submitted(state, ask_run_id):
        st.caption("Feedback submitted.")
        return

    st.caption("Feedback")
    rating = st.radio(
        "Rating",
        options=["up", "neutral", "down"],
        index=1,
        horizontal=True,
        key=f"{key_prefix}_rating",
        label_visibility="collapsed",
    )
    comment = st.text_area(
        "Comment",
        key=f"{key_prefix}_comment",
        placeholder="Optional comment",
        height=80,
    )
    if st.button("Submit feedback", key=f"{key_prefix}_submit_feedback"):
        payload = build_feedback_payload(
            ask_run_id=ask_run_id,
            rating=str(rating),
            comment=comment,
        )
        result = api_client.submit_feedback(
            base_url,
            ask_run_id=payload["ask_run_id"],
            rating=payload["rating"],
            comment=payload["comment"],
        )
        if result.ok:
            mark_feedback_submitted(state, ask_run_id)
            st.success("Feedback stored.")
        else:
            st.error(result.error or "Feedback could not be stored.")


def render_request_form(
    base_url: str,
    state: MutableMapping[str, Any],
    ask_run_id: str | None,
    *,
    key_prefix: str,
) -> None:
    import streamlit as st

    if not ask_run_id:
        return

    with st.expander("Create IT request from this answer", expanded=False):
        request_type = st.selectbox(
            "Request type",
            ["software", "access", "security_incident", "hardware", "general_it"],
            key=f"{key_prefix}_request_type",
        )
        requester_name = st.text_input("Requester name", key=f"{key_prefix}_requester_name")
        requester_email = st.text_input("Requester email", key=f"{key_prefix}_requester_email")
        title = st.text_input("Title", key=f"{key_prefix}_request_title")
        description = st.text_area("Description", key=f"{key_prefix}_request_description")
        priority = st.selectbox(
            "Priority",
            ["low", "normal", "high", "urgent"],
            index=1,
            key=f"{key_prefix}_request_priority",
        )
        metadata = _metadata_fields(request_type, key_prefix)

        if st.button("Create request", key=f"{key_prefix}_create_request"):
            payload = {
                "request_type": request_type,
                "requester_name": requester_name or None,
                "requester_email": requester_email or None,
                "title": title,
                "description": description,
                "priority": priority,
                "source_ask_run_id": ask_run_id,
                "metadata": metadata,
            }
            result = api_client.create_business_request(base_url, payload)
            if result.ok:
                request_id = str(result.data.get("request_id", ""))
                st.success(f"Request submitted: {request_id}")
                if request_id:
                    detail = api_client.get_business_request(base_url, request_id)
                    state["request_detail"] = detail.data if detail.ok else None
            else:
                st.error(result.error or "Request could not be created.")

    if state.get("request_detail"):
        with st.expander("Latest request detail"):
            st.json(state["request_detail"])


def build_source_pdf_url(base_url: str, citation: dict[str, Any]) -> str | None:
    explicit_url = citation.get("open_url") or citation.get("source_pdf_url")
    if explicit_url:
        return str(explicit_url)

    doc_id = citation.get("doc_id")
    if not doc_id:
        return None
    url = f"{base_url.rstrip('/')}/sources/{quote(str(doc_id), safe='')}/pdf"
    page_start = citation.get("page_start")
    if page_start not in (None, ""):
        url = f"{url}#page={quote(str(page_start), safe='')}"
    return url


def build_feedback_payload(
    ask_run_id: str,
    rating: str,
    comment: str | None = None,
) -> dict[str, Any]:
    return {
        "ask_run_id": ask_run_id,
        "rating": rating,
        "comment": comment or None,
    }


def visible_source_citation_ids(citations: list[dict[str, Any]]) -> list[int]:
    ids: list[int] = []
    for citation in citations:
        citation_id = citation.get("citation_id")
        try:
            ids.append(int(citation_id))
        except (TypeError, ValueError):
            continue
    return ids


def format_timing_caption(timing: dict[str, Any]) -> str | None:
    total_ms = _number_or_none(timing.get("total_ms"))
    qdrant_ms = _number_or_none(timing.get("qdrant_search_ms"))
    llm_ms = _number_or_none(timing.get("llm_ms"))
    parts: list[str] = []
    if total_ms is not None:
        parts.append(f"Generated in {total_ms / 1000:.1f}s")
    if qdrant_ms is not None:
        parts.append(f"Qdrant search {int(qdrant_ms)}ms")
    if llm_ms is not None:
        parts.append(f"LLM {llm_ms / 1000:.1f}s")
    return " · ".join(parts) if parts else None


def _metadata_fields(request_type: str, key_prefix: str) -> dict[str, Any]:
    import streamlit as st

    metadata: dict[str, Any] = {}
    if request_type == "software":
        metadata["software_name"] = st.text_input("Software name", key=f"{key_prefix}_software_name")
        metadata["business_justification"] = st.text_input(
            "Business justification",
            key=f"{key_prefix}_business_justification",
        )
    elif request_type == "access":
        metadata["system_name"] = st.text_input("System name", key=f"{key_prefix}_system_name")
        metadata["access_level"] = st.text_input("Access level", key=f"{key_prefix}_access_level")
    elif request_type == "security_incident":
        metadata["incident_time"] = st.text_input("Incident time", key=f"{key_prefix}_incident_time")
        metadata["affected_asset"] = st.text_input("Affected asset", key=f"{key_prefix}_affected_asset")
    elif request_type == "hardware":
        metadata["hardware_type"] = st.text_input("Hardware type", key=f"{key_prefix}_hardware_type")
    return {key: value for key, value in metadata.items() if value}


def _pages(citation: dict[str, Any]) -> str | None:
    start = citation.get("page_start")
    end = citation.get("page_end")
    if start in (None, "") and end in (None, ""):
        return None
    if start == end:
        return str(start)
    return f"{_value(start)}-{_value(end)}"


def _topic(citation: dict[str, Any]) -> str | None:
    topic = citation.get("topic")
    subtopic = citation.get("subtopic")
    if topic and subtopic:
        return f"{topic} / {subtopic}"
    return str(topic or subtopic) if topic or subtopic else None


def _value(value: Any) -> str:
    if value in (None, ""):
        return "unknown"
    return str(value)


def _number_or_none(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
