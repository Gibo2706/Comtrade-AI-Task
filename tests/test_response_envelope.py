import pytest

from src.generation.response_envelope import (
    ResponseEnvelopeError,
    ResponseEnvelopeStreamParser,
    parse_response_envelope,
)


def test_response_envelope_hides_control_header() -> None:
    mode, body = parse_response_envelope(
        "RESPONSE_MODE: out_of_scope\n\nI can help with IT and security questions."
    )

    assert mode == "out_of_scope"
    assert body == "I can help with IT and security questions."


def test_stream_parser_handles_header_split_across_provider_chunks() -> None:
    parser = ResponseEnvelopeStreamParser()
    visible: list[str] = []

    for chunk in ("RESP", "ONSE_MODE: ground", "ed_answer\n\nFollow", " these steps [1]."):
        visible.extend(parser.feed(chunk))
    visible.extend(parser.finish())

    assert parser.mode == "grounded_answer"
    assert visible == ["Follow", " these steps [1]."]


def test_stream_parser_preserves_legacy_unwrapped_output() -> None:
    parser = ResponseEnvelopeStreamParser()

    visible = parser.feed("Follow") + parser.feed(" these steps [1].") + parser.finish()

    assert parser.mode == "grounded_answer"
    assert "".join(visible) == "Follow these steps [1]."


def test_invalid_explicit_response_mode_fails_closed() -> None:
    with pytest.raises(ResponseEnvelopeError, match="Unsupported response mode"):
        parse_response_envelope("RESPONSE_MODE: make_things_up\n\nNope")


def test_draft_response_mode_is_supported() -> None:
    mode, body = parse_response_envelope(
        "RESPONSE_MODE: draft\n\nSubject: Lost company laptop"
    )

    assert mode == "draft"
    assert body == "Subject: Lost company laptop"
