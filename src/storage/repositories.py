from __future__ import annotations

import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from src.storage import sqlite as sqlite_store
from src.storage.migrations import initialize_schema
from src.storage.models import (
    AskRunCreate,
    AskRunRecord,
    BusinessRequestCreate,
    BusinessRequestRecord,
    ConversationCreate,
    ConversationMessageCreate,
    ConversationMessageRecord,
    ConversationRecord,
    FeedbackCreate,
    FeedbackRecord,
    StorageStats,
)


class AppRepository:
    def __init__(self, database_path: Path | str | None = None) -> None:
        self.database_path = (
            Path(database_path) if database_path is not None else sqlite_store.default_database_path()
        )
        self.initialize()

    def initialize(self) -> None:
        with self._connect() as connection:
            initialize_schema(connection)

    def create_ask_run(self, ask_run: AskRunCreate) -> AskRunRecord:
        ask_run_id = _new_id()
        created_at = _utc_now()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO ask_runs (
                    id,
                    question,
                    answer,
                    status,
                    guardrail_refused,
                    guardrail_reason,
                    query_intent_json,
                    citations_json,
                    used_citation_ids_json,
                    retrieval_json,
                    timing_json,
                    llm_provider,
                    llm_model,
                    prompt_tokens,
                    completion_tokens,
                    total_tokens,
                    error_message,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ask_run_id,
                    ask_run.question,
                    ask_run.answer,
                    ask_run.status,
                    int(ask_run.guardrail_refused),
                    ask_run.guardrail_reason,
                    _json_or_none(ask_run.query_intent),
                    _json_or_none(ask_run.citations),
                    _json_or_none(ask_run.used_citation_ids),
                    _json_or_none(ask_run.retrieval),
                    _json_or_none(ask_run.timing),
                    ask_run.llm_provider,
                    ask_run.llm_model,
                    ask_run.prompt_tokens,
                    ask_run.completion_tokens,
                    ask_run.total_tokens,
                    ask_run.error_message,
                    created_at,
                ),
            )
        record = self.get_ask_run(ask_run_id)
        if record is None:
            raise RuntimeError("Stored ask run could not be read back")
        return record

    def update_ask_run(self, ask_run_id: str, **values: Any) -> AskRunRecord:
        if not values:
            existing = self.get_ask_run(ask_run_id)
            if existing is None:
                raise KeyError(ask_run_id)
            return existing

        allowed_columns = {
            "answer",
            "status",
            "guardrail_refused",
            "guardrail_reason",
            "query_intent_json",
            "citations_json",
            "used_citation_ids_json",
            "retrieval_json",
            "timing_json",
            "llm_provider",
            "llm_model",
            "prompt_tokens",
            "completion_tokens",
            "total_tokens",
            "error_message",
        }
        unknown = sorted(set(values) - allowed_columns)
        if unknown:
            raise ValueError(f"Unsupported ask run update fields: {', '.join(unknown)}")

        assignments = ", ".join(f"{column} = ?" for column in values)
        parameters = [_sql_value(value) for value in values.values()]
        parameters.append(ask_run_id)
        with self._connect() as connection:
            connection.execute(
                f"UPDATE ask_runs SET {assignments} WHERE id = ?",
                parameters,
            )
        record = self.get_ask_run(ask_run_id)
        if record is None:
            raise KeyError(ask_run_id)
        return record

    def get_ask_run(self, ask_run_id: str) -> AskRunRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM ask_runs WHERE id = ?",
                (ask_run_id,),
            ).fetchone()
        return _ask_run_from_row(row) if row else None

    def list_recent_ask_runs(self, limit: int = 20) -> list[AskRunRecord]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM ask_runs
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (max(1, int(limit)),),
            ).fetchall()
        return [_ask_run_from_row(row) for row in rows]

    def create_feedback(self, feedback: FeedbackCreate) -> FeedbackRecord:
        feedback_id = _new_id()
        created_at = _utc_now()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO feedback (
                    id,
                    ask_run_id,
                    rating,
                    reason,
                    comment,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    feedback_id,
                    feedback.ask_run_id,
                    feedback.rating,
                    feedback.reason,
                    feedback.comment,
                    created_at,
                ),
            )
            row = connection.execute(
                "SELECT * FROM feedback WHERE id = ?",
                (feedback_id,),
            ).fetchone()
        return _feedback_from_row(row)

    def create_business_request(
        self,
        request: BusinessRequestCreate,
    ) -> BusinessRequestRecord:
        request_id = _new_id()
        now = _utc_now()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO business_requests (
                    id,
                    request_type,
                    requester_name,
                    requester_email,
                    title,
                    description,
                    priority,
                    status,
                    source_ask_run_id,
                    metadata_json,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'submitted', ?, ?, ?, ?)
                """,
                (
                    request_id,
                    request.request_type,
                    request.requester_name,
                    request.requester_email,
                    request.title,
                    request.description,
                    request.priority,
                    request.source_ask_run_id,
                    _json_or_none(request.metadata),
                    now,
                    now,
                ),
            )
        record = self.get_business_request(request_id)
        if record is None:
            raise RuntimeError("Stored business request could not be read back")
        return record

    def get_business_request(self, request_id: str) -> BusinessRequestRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM business_requests WHERE id = ?",
                (request_id,),
            ).fetchone()
        return _business_request_from_row(row) if row else None

    def create_conversation(
        self,
        conversation: ConversationCreate | None = None,
    ) -> ConversationRecord:
        conversation = conversation or ConversationCreate()
        conversation_id = conversation.conversation_id or _new_id()
        now = _utc_now()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO conversations (
                    id,
                    title,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    conversation_id,
                    conversation.title,
                    now,
                    now,
                ),
            )
            if conversation.title:
                connection.execute(
                    """
                    UPDATE conversations
                    SET title = ?, updated_at = ?
                    WHERE id = ? AND (title IS NULL OR title = '')
                    """,
                    (conversation.title, now, conversation_id),
                )
        record = self.get_conversation(conversation_id)
        if record is None:
            raise RuntimeError("Stored conversation could not be read back")
        return record

    def get_conversation(self, conversation_id: str) -> ConversationRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM conversations WHERE id = ?",
                (conversation_id,),
            ).fetchone()
        return _conversation_from_row(row) if row else None

    def delete_conversation(self, conversation_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM conversations WHERE id = ?",
                (conversation_id,),
            )
        return cursor.rowcount > 0

    def add_conversation_message(
        self,
        message: ConversationMessageCreate,
    ) -> ConversationMessageRecord:
        message_id = _new_id()
        now = _utc_now()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO conversation_messages (
                    id,
                    conversation_id,
                    role,
                    content,
                    ask_run_id,
                    citations_json,
                    timing_json,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    message_id,
                    message.conversation_id,
                    message.role,
                    message.content,
                    message.ask_run_id,
                    _json_or_none(message.citations),
                    _json_or_none(message.timing),
                    now,
                ),
            )
            connection.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, message.conversation_id),
            )
            row = connection.execute(
                "SELECT * FROM conversation_messages WHERE id = ?",
                (message_id,),
            ).fetchone()
        return _conversation_message_from_row(row)

    def list_conversation_messages(
        self,
        conversation_id: str,
        limit: int | None = None,
    ) -> list[ConversationMessageRecord]:
        sql = """
            SELECT *
            FROM conversation_messages
            WHERE conversation_id = ?
            ORDER BY created_at ASC
        """
        parameters: list[Any] = [conversation_id]
        if limit is not None:
            sql += " LIMIT ?"
            parameters.append(max(1, int(limit)))
        with self._connect() as connection:
            rows = connection.execute(sql, parameters).fetchall()
        return [_conversation_message_from_row(row) for row in rows]

    def list_recent_conversation_messages(
        self,
        conversation_id: str,
        limit: int,
    ) -> list[ConversationMessageRecord]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM conversation_messages
                WHERE conversation_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (conversation_id, max(1, int(limit))),
            ).fetchall()
        return list(reversed([_conversation_message_from_row(row) for row in rows]))

    def get_stats(self) -> StorageStats:
        with self._connect() as connection:
            ask_runs_total = _count(connection, "ask_runs")
            feedback_total = _count(connection, "feedback")
            business_requests_total = _count(connection, "business_requests")
            last_row = connection.execute(
                "SELECT created_at FROM ask_runs ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
            timing_rows = connection.execute(
                "SELECT timing_json FROM ask_runs WHERE timing_json IS NOT NULL"
            ).fetchall()
            retrieval_rows = connection.execute(
                "SELECT retrieval_json FROM ask_runs WHERE retrieval_json IS NOT NULL"
            ).fetchall()
            guardrail_row = connection.execute(
                "SELECT COUNT(*) AS value FROM ask_runs WHERE guardrail_refused = 1"
            ).fetchone()

        timings = [_json_loads(row["timing_json"], {}) for row in timing_rows]
        retrievals = [_json_loads(row["retrieval_json"], {}) for row in retrieval_rows]
        return StorageStats(
            ask_runs_total=ask_runs_total,
            feedback_total=feedback_total,
            business_requests_total=business_requests_total,
            last_ask_run_at=last_row["created_at"] if last_row else None,
            average_total_latency_ms=_average_timing(timings, "total_ms"),
            average_llm_latency_ms=_average_timing(timings, "llm_ms"),
            average_qdrant_search_ms=_average_timing(timings, "qdrant_search_ms"),
            average_lexical_ms=_average_timing(timings, "lexical_ms"),
            average_hybrid_ms=_average_timing(timings, "hybrid_ms"),
            retrieval_mode_counts=_retrieval_mode_counts(retrievals),
            guardrail_refusal_count=int(guardrail_row["value"]) if guardrail_row else 0,
        )

    def healthcheck(self) -> bool:
        return sqlite_store.healthcheck(self.database_path)

    def _connect(self) -> sqlite3.Connection:
        return sqlite_store.connect(self.database_path)


def _ask_run_from_row(row: sqlite3.Row) -> AskRunRecord:
    return AskRunRecord(
        id=row["id"],
        question=row["question"],
        status=row["status"],
        answer=row["answer"],
        guardrail_refused=bool(row["guardrail_refused"]),
        guardrail_reason=row["guardrail_reason"],
        query_intent=_json_loads(row["query_intent_json"], None),
        citations=_json_loads(row["citations_json"], []),
        used_citation_ids=_json_loads(row["used_citation_ids_json"], []),
        retrieval=_json_loads(row["retrieval_json"], {}),
        timing=_json_loads(row["timing_json"], {}),
        llm_provider=row["llm_provider"],
        llm_model=row["llm_model"],
        prompt_tokens=row["prompt_tokens"],
        completion_tokens=row["completion_tokens"],
        total_tokens=row["total_tokens"],
        error_message=row["error_message"],
        created_at=row["created_at"],
    )


def _feedback_from_row(row: sqlite3.Row) -> FeedbackRecord:
    return FeedbackRecord(
        id=row["id"],
        ask_run_id=row["ask_run_id"],
        rating=row["rating"],
        reason=row["reason"],
        comment=row["comment"],
        created_at=row["created_at"],
    )


def _business_request_from_row(row: sqlite3.Row) -> BusinessRequestRecord:
    return BusinessRequestRecord(
        id=row["id"],
        request_type=row["request_type"],
        requester_name=row["requester_name"],
        requester_email=row["requester_email"],
        title=row["title"],
        description=row["description"],
        priority=row["priority"],
        status=row["status"],
        source_ask_run_id=row["source_ask_run_id"],
        metadata=_json_loads(row["metadata_json"], {}),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _conversation_from_row(row: sqlite3.Row) -> ConversationRecord:
    return ConversationRecord(
        id=row["id"],
        title=row["title"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _conversation_message_from_row(row: sqlite3.Row) -> ConversationMessageRecord:
    return ConversationMessageRecord(
        id=row["id"],
        conversation_id=row["conversation_id"],
        role=row["role"],
        content=row["content"],
        ask_run_id=row["ask_run_id"],
        citations=_json_loads(row["citations_json"], []),
        timing=_json_loads(row["timing_json"], {}),
        created_at=row["created_at"],
    )


def _count(connection: sqlite3.Connection, table_name: str) -> int:
    row = connection.execute(f"SELECT COUNT(*) AS value FROM {table_name}").fetchone()
    return int(row["value"])


def _average_timing(timings: list[dict[str, Any]], key: str) -> int | None:
    values: list[int] = []
    for timing in timings:
        value = timing.get(key)
        if isinstance(value, (int, float)):
            values.append(int(value))
    if not values:
        return None
    return int(sum(values) / len(values))


def _retrieval_mode_counts(retrievals: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for retrieval in retrievals:
        mode = str(retrieval.get("retrieval_mode") or "unknown")
        counts[mode] = counts.get(mode, 0) + 1
    return counts


def _sql_value(value: Any) -> Any:
    if isinstance(value, (dict, list, tuple)):
        return _json_or_none(value)
    if isinstance(value, bool):
        return int(value)
    return value


def _json_or_none(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _json_loads(value: str | None, default: Any) -> Any:
    if value in (None, ""):
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


def _new_id() -> str:
    return str(uuid.uuid4())


def _utc_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(timespec="seconds")
