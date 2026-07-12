from __future__ import annotations

import os


def configure_deepeval_runtime() -> None:
    """Apply the repository's local-only DeepEval privacy policy.

    Call this before importing DeepEval. Assignments are intentional: evaluation
    runs in this repository must not silently inherit telemetry or cloud tracing
    settings from an operator's global environment.
    """

    os.environ["DEEPEVAL_DISABLE_DOTENV"] = "1"
    os.environ["DEEPEVAL_TELEMETRY_OPT_OUT"] = "YES"
    os.environ["CONFIDENT_TRACING_ENABLED"] = "NO"
    os.environ["CONFIDENT_OPEN_BROWSER"] = "NO"
