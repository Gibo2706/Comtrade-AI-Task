from __future__ import annotations

import sqlite3


def initialize_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS ask_runs (
            id TEXT PRIMARY KEY,
            question TEXT NOT NULL,
            answer TEXT,
            status TEXT NOT NULL,
            guardrail_refused INTEGER NOT NULL DEFAULT 0,
            guardrail_reason TEXT,
            query_intent_json TEXT,
            citations_json TEXT,
            used_citation_ids_json TEXT,
            retrieval_json TEXT,
            timing_json TEXT,
            llm_provider TEXT,
            llm_model TEXT,
            prompt_tokens INTEGER,
            completion_tokens INTEGER,
            total_tokens INTEGER,
            error_message TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS feedback (
            id TEXT PRIMARY KEY,
            ask_run_id TEXT,
            rating TEXT NOT NULL,
            reason TEXT,
            comment TEXT,
            created_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_feedback_ask_run_id
            ON feedback (ask_run_id);

        CREATE TABLE IF NOT EXISTS business_requests (
            id TEXT PRIMARY KEY,
            request_type TEXT NOT NULL,
            requester_name TEXT,
            requester_email TEXT,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            priority TEXT,
            status TEXT NOT NULL DEFAULT 'submitted',
            source_ask_run_id TEXT,
            metadata_json TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_business_requests_source_ask_run_id
            ON business_requests (source_ask_run_id);

        CREATE TABLE IF NOT EXISTS app_events (
            id TEXT PRIMARY KEY,
            event_type TEXT,
            payload_json TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS conversations (
            id TEXT PRIMARY KEY,
            title TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_conversations_updated_at
            ON conversations (updated_at DESC);

        CREATE TABLE IF NOT EXISTS conversation_dialogue_states (
            conversation_id TEXT PRIMARY KEY,
            state_json TEXT NOT NULL,
            revision INTEGER NOT NULL CHECK (revision >= 1),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (conversation_id) REFERENCES conversations (id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS conversation_messages (
            id TEXT PRIMARY KEY,
            conversation_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            ask_run_id TEXT,
            citations_json TEXT,
            timing_json TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (conversation_id) REFERENCES conversations (id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_conversation_messages_conversation_created
            ON conversation_messages (conversation_id, created_at);

        CREATE TABLE IF NOT EXISTS conversation_summaries (
            conversation_id TEXT PRIMARY KEY,
            summary_text TEXT NOT NULL,
            summarized_message_count INTEGER NOT NULL
                CHECK (summarized_message_count >= 0),
            revision INTEGER NOT NULL CHECK (revision >= 1),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (conversation_id) REFERENCES conversations (id) ON DELETE CASCADE
        );
        """
    )
