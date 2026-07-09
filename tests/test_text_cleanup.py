from src.generation.text_cleanup import clean_generated_answer


def test_cleanup_fixes_known_joined_word_artifacts() -> None:
    text = "Open a ticketor call support, but do notapprove the request."

    assert clean_generated_answer(text) == "Open a ticket or call support, but do not approve the request."


def test_cleanup_fixes_punctuation_and_click_artifacts() -> None:
    text = "This is available.If the linkclicked,attachment opened, stopusing the laptop."

    assert clean_generated_answer(text) == (
        "This is available. If the link clicked, attachment opened, stop using the laptop."
    )


def test_cleanup_preserves_citations() -> None:
    text = "Report it immediately. [1][2] Follow the approved steps [1, 2]."

    assert clean_generated_answer(text) == "Report it immediately. [1][2] Follow the approved steps [1, 2]."


def test_cleanup_preserves_urls_and_file_paths() -> None:
    text = (
        "See https://example.com/path?a=1,b=2 and "
        "src/generation/answer.py.If needed, open data/raw/internal/doc.pdf."
    )

    assert clean_generated_answer(text) == (
        "See https://example.com/path?a=1,b=2 and "
        "src/generation/answer.py. If needed, open data/raw/internal/doc.pdf."
    )


def test_cleanup_leaves_normal_text_unchanged() -> None:
    text = "Use MFA and VPN. Keep SEV2 tickets separate from Qdrant chunk_id metadata."

    assert clean_generated_answer(text) == text
