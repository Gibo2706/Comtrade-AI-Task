from __future__ import annotations

import json
import re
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
    ConversationDialogueStateRecord,
    ConversationListRecord,
    ConversationMessageCreate,
    ConversationMessageRecord,
    ConversationRecord,
    ConversationSummaryRecord,
    DialogueStateTransition,
    FeedbackCreate,
    FeedbackRecord,
    FinalizedConversationTurn,
    StorageStats,
)


MAX_DIALOGUE_STATE_JSON_BYTES = 64 * 1024
MAX_CONVERSATION_SUMMARY_CHARS = 16_000
MAX_CONVERSATION_TITLE_CHARS = 80


class DialogueStateConflictError(RuntimeError):
    """Raised when a dialogue-state compare-and-swap precondition fails."""


class ConversationSummaryConflictError(RuntimeError):
    """Raised when a conversation-summary compare-and-swap precondition fails."""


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
            record = _insert_ask_run(
                connection,
                ask_run=ask_run,
                ask_run_id=ask_run_id,
                created_at=created_at,
            )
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

    def list_conversations(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ConversationListRecord]:
        normalized_limit = max(1, int(limit))
        normalized_offset = max(0, int(offset))
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    c.*,
                    (
                        SELECT COUNT(*)
                        FROM conversation_messages AS counted_message
                        WHERE counted_message.conversation_id = c.id
                    ) AS message_count,
                    (
                        SELECT latest_message.content
                        FROM conversation_messages AS latest_message
                        WHERE latest_message.conversation_id = c.id
                        ORDER BY latest_message.created_at DESC, latest_message.rowid DESC
                        LIMIT 1
                    ) AS preview
                FROM conversations AS c
                ORDER BY c.updated_at DESC, c.rowid DESC
                LIMIT ? OFFSET ?
                """,
                (normalized_limit, normalized_offset),
            ).fetchall()
        return [_conversation_list_from_row(row) for row in rows]

    def get_conversation_dialogue_state(
        self,
        conversation_id: str,
    ) -> ConversationDialogueStateRecord | None:
        with self._connect() as connection:
            return _get_conversation_dialogue_state(connection, conversation_id)

    def get_conversation_summary(
        self,
        conversation_id: str,
    ) -> ConversationSummaryRecord | None:
        with self._connect() as connection:
            return _get_conversation_summary(connection, conversation_id)

    def set_conversation_summary(
        self,
        conversation_id: str,
        *,
        summary_text: str,
        summarized_message_count: int,
        expected_revision: int,
    ) -> ConversationSummaryRecord:
        _validate_expected_revision(expected_revision)
        normalized_summary = _normalized_conversation_summary(summary_text)
        normalized_count = int(summarized_message_count)
        if normalized_count <= 0:
            raise ValueError("summarized_message_count must be positive")

        with self._connect() as connection:
            _require_conversation(connection, conversation_id)
            total_message_count = _conversation_message_count(connection, conversation_id)
            if normalized_count > total_message_count:
                raise ValueError(
                    "summarized_message_count cannot exceed stored message count"
                )
            current = _get_conversation_summary(connection, conversation_id)
            if expected_revision == 0:
                if current is not None:
                    raise ConversationSummaryConflictError(
                        "Conversation summary already exists; expected revision 0"
                    )
                revision = 1
                now = _utc_now()
                try:
                    connection.execute(
                        """
                        INSERT INTO conversation_summaries (
                            conversation_id,
                            summary_text,
                            summarized_message_count,
                            revision,
                            created_at,
                            updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            conversation_id,
                            normalized_summary,
                            normalized_count,
                            revision,
                            now,
                            now,
                        ),
                    )
                except sqlite3.IntegrityError as exc:
                    raise ConversationSummaryConflictError(
                        "Conversation summary was created concurrently"
                    ) from exc
            else:
                if current is None or current.revision != expected_revision:
                    raise ConversationSummaryConflictError(
                        f"Conversation summary revision conflict; expected {expected_revision}"
                    )
                if normalized_count <= current.summarized_message_count:
                    raise ValueError(
                        "summarized_message_count must advance the existing summary"
                    )
                revision = expected_revision + 1
                now = _utc_now()
                cursor = connection.execute(
                    """
                    UPDATE conversation_summaries
                    SET summary_text = ?,
                        summarized_message_count = ?,
                        revision = ?,
                        updated_at = ?
                    WHERE conversation_id = ? AND revision = ?
                    """,
                    (
                        normalized_summary,
                        normalized_count,
                        revision,
                        now,
                        conversation_id,
                        expected_revision,
                    ),
                )
                if cursor.rowcount != 1:
                    raise ConversationSummaryConflictError(
                        f"Conversation summary revision conflict; expected {expected_revision}"
                    )

            stored = _get_conversation_summary(connection, conversation_id)
            if stored is None or stored.revision != revision:
                raise RuntimeError("Stored conversation summary could not be read back")
            return stored

    def set_conversation_dialogue_state(
        self,
        conversation_id: str,
        state: dict[str, Any],
        *,
        expected_revision: int | None = None,
    ) -> ConversationDialogueStateRecord:
        _validate_expected_revision(expected_revision)
        with self._connect() as connection:
            _require_conversation(connection, conversation_id)
            return _upsert_conversation_dialogue_state(
                connection,
                conversation_id=conversation_id,
                state=state,
                expected_revision=expected_revision,
                now=_utc_now(),
            )

    def delete_conversation_dialogue_state(
        self,
        conversation_id: str,
        *,
        expected_revision: int | None = None,
    ) -> bool:
        _validate_expected_revision(expected_revision)
        with self._connect() as connection:
            _require_conversation(connection, conversation_id)
            return _delete_conversation_dialogue_state(
                connection,
                conversation_id=conversation_id,
                expected_revision=expected_revision,
            )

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
            record = _insert_conversation_message(
                connection,
                message=message,
                message_id=message_id,
                created_at=now,
            )
            if message.role == "user":
                _set_conversation_title_if_blank(
                    connection,
                    conversation_id=message.conversation_id,
                    first_user_message=message.content,
                )
            connection.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, message.conversation_id),
            )
        return record

    def finalize_conversation_turn(
        self,
        conversation_id: str,
        ask_run: AskRunCreate,
        original_user_message: str,
        final_assistant_message: str,
        state_transition: DialogueStateTransition | None = None,
    ) -> FinalizedConversationTurn:
        _validate_finalized_turn(
            ask_run=ask_run,
            original_user_message=original_user_message,
            final_assistant_message=final_assistant_message,
        )
        transition = state_transition or DialogueStateTransition()
        now = _utc_now()
        ask_run_id = _new_id()

        with self._connect() as connection:
            _require_conversation(connection, conversation_id)
            ask_run_record = _insert_ask_run(
                connection,
                ask_run=ask_run,
                ask_run_id=ask_run_id,
                created_at=now,
            )
            user_message = _insert_conversation_message(
                connection,
                message=ConversationMessageCreate(
                    conversation_id=conversation_id,
                    role="user",
                    content=original_user_message,
                    ask_run_id=ask_run_id,
                ),
                message_id=_new_id(),
                created_at=now,
            )
            assistant_message = _insert_conversation_message(
                connection,
                message=ConversationMessageCreate(
                    conversation_id=conversation_id,
                    role="assistant",
                    content=final_assistant_message,
                    ask_run_id=ask_run_id,
                    citations=list(ask_run.citations),
                    timing=dict(ask_run.timing),
                ),
                message_id=_new_id(),
                created_at=now,
            )
            dialogue_state = _apply_dialogue_state_transition(
                connection,
                conversation_id=conversation_id,
                transition=transition,
                now=now,
            )
            _set_conversation_title_if_blank(
                connection,
                conversation_id=conversation_id,
                first_user_message=original_user_message,
            )
            connection.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, conversation_id),
            )

        return FinalizedConversationTurn(
            ask_run=ask_run_record,
            user_message=user_message,
            assistant_message=assistant_message,
            dialogue_state=dialogue_state,
        )

    def list_conversation_messages(
        self,
        conversation_id: str,
        limit: int | None = None,
    ) -> list[ConversationMessageRecord]:
        sql = """
            SELECT *
            FROM conversation_messages
            WHERE conversation_id = ?
            ORDER BY created_at ASC, rowid ASC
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
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (conversation_id, max(1, int(limit))),
            ).fetchall()
        return list(reversed([_conversation_message_from_row(row) for row in rows]))

    def list_conversation_messages_after_count(
        self,
        conversation_id: str,
        *,
        message_count: int,
        limit: int | None = None,
    ) -> list[ConversationMessageRecord]:
        normalized_offset = max(0, int(message_count))
        normalized_limit = -1 if limit is None else max(1, int(limit))
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM conversation_messages
                WHERE conversation_id = ?
                ORDER BY created_at ASC, rowid ASC
                LIMIT ? OFFSET ?
                """,
                (conversation_id, normalized_limit, normalized_offset),
            ).fetchall()
        return [_conversation_message_from_row(row) for row in rows]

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


def _insert_ask_run(
    connection: sqlite3.Connection,
    *,
    ask_run: AskRunCreate,
    ask_run_id: str,
    created_at: str,
) -> AskRunRecord:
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
    row = connection.execute(
        "SELECT * FROM ask_runs WHERE id = ?",
        (ask_run_id,),
    ).fetchone()
    if row is None:
        raise RuntimeError("Stored ask run could not be read back")
    return _ask_run_from_row(row)


def _insert_conversation_message(
    connection: sqlite3.Connection,
    *,
    message: ConversationMessageCreate,
    message_id: str,
    created_at: str,
) -> ConversationMessageRecord:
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
            created_at,
        ),
    )
    row = connection.execute(
        "SELECT * FROM conversation_messages WHERE id = ?",
        (message_id,),
    ).fetchone()
    if row is None:
        raise RuntimeError("Stored conversation message could not be read back")
    return _conversation_message_from_row(row)


def _set_conversation_title_if_blank(
    connection: sqlite3.Connection,
    *,
    conversation_id: str,
    first_user_message: str,
) -> None:
    title = _conversation_title(first_user_message)
    if not title:
        return
    connection.execute(
        """
        UPDATE conversations
        SET title = ?
        WHERE id = ? AND (title IS NULL OR TRIM(title) = '')
        """,
        (title, conversation_id),
    )


def _get_conversation_dialogue_state(
    connection: sqlite3.Connection,
    conversation_id: str,
) -> ConversationDialogueStateRecord | None:
    row = connection.execute(
        "SELECT * FROM conversation_dialogue_states WHERE conversation_id = ?",
        (conversation_id,),
    ).fetchone()
    return _conversation_dialogue_state_from_row(row) if row else None


def _get_conversation_summary(
    connection: sqlite3.Connection,
    conversation_id: str,
) -> ConversationSummaryRecord | None:
    row = connection.execute(
        "SELECT * FROM conversation_summaries WHERE conversation_id = ?",
        (conversation_id,),
    ).fetchone()
    return _conversation_summary_from_row(row) if row else None


def _upsert_conversation_dialogue_state(
    connection: sqlite3.Connection,
    *,
    conversation_id: str,
    state: dict[str, Any],
    expected_revision: int | None,
    now: str,
) -> ConversationDialogueStateRecord:
    current = _get_conversation_dialogue_state(connection, conversation_id)
    target_revision = _target_dialogue_state_revision(
        current=current,
        expected_revision=expected_revision,
    )
    normalized_state, state_json = _canonical_dialogue_state(
        state,
        target_revision=target_revision,
    )
    if expected_revision is None:
        connection.execute(
            """
            INSERT INTO conversation_dialogue_states (
                conversation_id,
                state_json,
                revision,
                created_at,
                updated_at
            )
            VALUES (?, ?, 1, ?, ?)
            ON CONFLICT(conversation_id) DO UPDATE SET
                state_json = excluded.state_json,
                revision = conversation_dialogue_states.revision + 1,
                updated_at = excluded.updated_at
            """,
            (conversation_id, state_json, now, now),
        )
    elif expected_revision == 0:
        try:
            connection.execute(
                """
                INSERT INTO conversation_dialogue_states (
                    conversation_id,
                    state_json,
                    revision,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, 1, ?, ?)
                """,
                (conversation_id, state_json, now, now),
            )
        except sqlite3.IntegrityError as exc:
            raise DialogueStateConflictError(
                "Dialogue state already exists; expected revision 0"
            ) from exc
    else:
        cursor = connection.execute(
            """
            UPDATE conversation_dialogue_states
            SET state_json = ?, revision = revision + 1, updated_at = ?
            WHERE conversation_id = ? AND revision = ?
            """,
            (state_json, now, conversation_id, expected_revision),
        )
        if cursor.rowcount != 1:
            raise DialogueStateConflictError(
                f"Dialogue state revision conflict; expected {expected_revision}"
            )

    record = _get_conversation_dialogue_state(connection, conversation_id)
    if record is None:
        raise RuntimeError("Stored dialogue state could not be read back")
    if record.revision != target_revision or record.state != normalized_state:
        raise RuntimeError("Stored dialogue state did not round-trip correctly")
    return record


def _delete_conversation_dialogue_state(
    connection: sqlite3.Connection,
    *,
    conversation_id: str,
    expected_revision: int | None,
) -> bool:
    if expected_revision == 0:
        if _get_conversation_dialogue_state(connection, conversation_id) is None:
            return False
        raise DialogueStateConflictError(
            "Dialogue state exists; expected revision 0"
        )

    if expected_revision is None:
        cursor = connection.execute(
            "DELETE FROM conversation_dialogue_states WHERE conversation_id = ?",
            (conversation_id,),
        )
    else:
        cursor = connection.execute(
            """
            DELETE FROM conversation_dialogue_states
            WHERE conversation_id = ? AND revision = ?
            """,
            (conversation_id, expected_revision),
        )
        if cursor.rowcount != 1:
            raise DialogueStateConflictError(
                f"Dialogue state revision conflict; expected {expected_revision}"
            )
    return cursor.rowcount == 1


def _apply_dialogue_state_transition(
    connection: sqlite3.Connection,
    *,
    conversation_id: str,
    transition: DialogueStateTransition,
    now: str,
) -> ConversationDialogueStateRecord | None:
    _validate_expected_revision(transition.expected_revision)
    if transition.action == "preserve":
        return _get_conversation_dialogue_state(connection, conversation_id)
    if transition.action == "delete":
        _delete_conversation_dialogue_state(
            connection,
            conversation_id=conversation_id,
            expected_revision=transition.expected_revision,
        )
        return None
    if transition.action == "upsert" and transition.state is not None:
        return _upsert_conversation_dialogue_state(
            connection,
            conversation_id=conversation_id,
            state=transition.state,
            expected_revision=transition.expected_revision,
            now=now,
        )
    raise ValueError(f"Unsupported dialogue-state transition: {transition.action!r}")


def _require_conversation(
    connection: sqlite3.Connection,
    conversation_id: str,
) -> None:
    if not conversation_id.strip():
        raise ValueError("conversation_id cannot be blank")
    row = connection.execute(
        "SELECT 1 FROM conversations WHERE id = ?",
        (conversation_id,),
    ).fetchone()
    if row is None:
        raise KeyError(f"Unknown conversation_id: {conversation_id}")


def _validate_finalized_turn(
    *,
    ask_run: AskRunCreate,
    original_user_message: str,
    final_assistant_message: str,
) -> None:
    if ask_run.status not in {"success", "refused"}:
        raise ValueError("Only completed success or refusal runs can finalize a turn")
    if original_user_message != ask_run.question:
        raise ValueError("Original user message must match the ask-run question")
    if not original_user_message.strip():
        raise ValueError("Original user message cannot be blank")
    if final_assistant_message != ask_run.answer:
        raise ValueError("Final assistant message must match the ask-run answer")
    if not final_assistant_message.strip():
        raise ValueError("Final assistant message cannot be blank")


def _validate_expected_revision(expected_revision: int | None) -> None:
    if expected_revision is None:
        return
    if isinstance(expected_revision, bool) or not isinstance(expected_revision, int):
        raise TypeError("expected_revision must be an integer")
    if expected_revision < 0:
        raise ValueError("expected_revision cannot be negative")


def _normalized_conversation_summary(value: str) -> str:
    normalized = str(value or "").strip()
    if not normalized:
        raise ValueError("summary_text cannot be blank")
    if len(normalized) > MAX_CONVERSATION_SUMMARY_CHARS:
        raise ValueError(
            f"summary_text cannot exceed {MAX_CONVERSATION_SUMMARY_CHARS} characters"
        )
    return normalized


def _conversation_message_count(
    connection: sqlite3.Connection,
    conversation_id: str,
) -> int:
    row = connection.execute(
        """
        SELECT COUNT(*) AS value
        FROM conversation_messages
        WHERE conversation_id = ?
        """,
        (conversation_id,),
    ).fetchone()
    return int(row["value"] if row else 0)


def _target_dialogue_state_revision(
    *,
    current: ConversationDialogueStateRecord | None,
    expected_revision: int | None,
) -> int:
    if expected_revision is None:
        return current.revision + 1 if current is not None else 1
    return expected_revision + 1 if expected_revision > 0 else 1


def _canonical_dialogue_state(
    state: dict[str, Any],
    *,
    target_revision: int,
) -> tuple[dict[str, Any], str]:
    if not isinstance(state, dict) or not state:
        raise ValueError("Dialogue state must be a non-empty JSON object")
    incoming_revision = state.get("revision")
    if incoming_revision is not None and (
        isinstance(incoming_revision, bool)
        or not isinstance(incoming_revision, int)
        or incoming_revision != target_revision
    ):
        raise ValueError(
            f"Dialogue state revision must equal target revision {target_revision}"
        )
    normalized_input = {**state, "revision": target_revision}
    _validate_json_value(normalized_input, depth=0)
    try:
        serialized = json.dumps(
            normalized_input,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        normalized = json.loads(serialized)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError("Dialogue state must contain only valid JSON values") from exc
    if len(serialized.encode("utf-8")) > MAX_DIALOGUE_STATE_JSON_BYTES:
        raise ValueError("Dialogue state exceeds the storage size limit")
    if not isinstance(normalized, dict):
        raise ValueError("Dialogue state must be a JSON object")
    return normalized, serialized


def _validate_json_value(value: Any, *, depth: int) -> None:
    if depth > 8:
        raise ValueError("Dialogue state exceeds the nesting limit")
    if value is None or isinstance(value, (str, int, float, bool)):
        return
    if isinstance(value, dict):
        for key, nested_value in value.items():
            if not isinstance(key, str) or not key or len(key) > 128:
                raise ValueError("Dialogue state keys must be non-empty strings")
            _validate_json_value(nested_value, depth=depth + 1)
        return
    if isinstance(value, (list, tuple)):
        for nested_value in value:
            _validate_json_value(nested_value, depth=depth + 1)
        return
    raise ValueError("Dialogue state must contain only valid JSON values")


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


def _conversation_list_from_row(row: sqlite3.Row) -> ConversationListRecord:
    preview = re.sub(r"\s+", " ", str(row["preview"] or "")).strip()
    if len(preview) > 160:
        preview = f"{preview[:157].rstrip()}..."
    return ConversationListRecord(
        id=row["id"],
        title=row["title"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        message_count=int(row["message_count"] or 0),
        preview=preview or None,
    )


def _conversation_dialogue_state_from_row(
    row: sqlite3.Row,
) -> ConversationDialogueStateRecord:
    state = _json_loads(row["state_json"], None)
    if not isinstance(state, dict) or not state:
        raise RuntimeError("Stored dialogue state is invalid")
    revision = int(row["revision"])
    if state.get("revision") != revision:
        raise RuntimeError("Stored dialogue state revision is inconsistent")
    return ConversationDialogueStateRecord(
        conversation_id=row["conversation_id"],
        state=state,
        revision=revision,
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _conversation_summary_from_row(row: sqlite3.Row) -> ConversationSummaryRecord:
    return ConversationSummaryRecord(
        conversation_id=row["conversation_id"],
        summary_text=row["summary_text"],
        summarized_message_count=int(row["summarized_message_count"]),
        revision=int(row["revision"]),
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


def _conversation_title(first_user_message: str) -> str:
    normalized = re.sub(r"\s+", " ", str(first_user_message or "")).strip()
    if len(normalized) <= MAX_CONVERSATION_TITLE_CHARS:
        return normalized
    shortened = normalized[: MAX_CONVERSATION_TITLE_CHARS - 3].rstrip()
    if " " in shortened:
        shortened = shortened.rsplit(" ", 1)[0].rstrip()
    return f"{shortened}..." if shortened else normalized[:MAX_CONVERSATION_TITLE_CHARS]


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
