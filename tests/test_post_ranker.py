from src.retrieval.models import SearchResult
from src.retrieval.post_ranker import post_rank_results
from src.retrieval.query_intent import classify_query


def test_internal_document_gets_boosted_for_procedural_query() -> None:
    intent = classify_query("What should I do if I clicked a phishing link?")
    results = [
        _result(
            rank=1,
            score=0.50,
            doc_id="pub_cisa_phishing_guidance",
            title="CISA Phishing Guidance",
            topic="phishing",
            authority_rank=2,
        ),
        _result(
            rank=2,
            score=0.46,
            doc_id="int_internal_security_escalation_matrix",
            title="Internal Security Escalation Matrix",
            topic="security_escalation",
            authority_rank=1,
        ),
    ]

    ranked = post_rank_results("What should I do if I clicked a phishing link?", intent, results)

    assert ranked[0].payload["doc_id"] == "int_internal_security_escalation_matrix"
    assert ranked[0].score == 0.46
    assert ranked[0].adjusted_score is not None
    assert ranked[0].adjusted_score > ranked[0].score
    assert "internal_procedure_boost" in ranked[0].ranking_reasons
    assert "target_internal_document_boost" in ranked[0].ranking_reasons


def test_front_matter_chunk_gets_penalized() -> None:
    intent = classify_query("What is phishing?")
    result = _result(
        rank=1,
        score=0.70,
        doc_id="pub_cisa_phishing_guidance",
        title="CISA Phishing Guidance",
        topic="phishing",
        authority_rank=2,
        text="Disclaimer. This publication is available free of charge from https://example.test.",
    )

    ranked = post_rank_results("What is phishing?", intent, [result])

    assert "front_matter_penalty" in ranked[0].ranking_reasons
    assert ranked[0].adjusted_score is not None
    assert ranked[0].adjusted_score < ranked[0].score


def test_table_of_contents_chunk_gets_penalized() -> None:
    intent = classify_query("What is phishing?")
    result = _result(
        rank=1,
        score=0.70,
        doc_id="pub_cisa_phishing_guidance",
        title="CISA Phishing Guidance",
        topic="phishing",
        authority_rank=2,
        section="Table of Contents",
        text="TABLE OF CONTENTS 1 Introduction 2 Guidance 3 Resources",
    )

    ranked = post_rank_results("What is phishing?", intent, [result])

    assert "table_of_contents_penalty" in ranked[0].ranking_reasons
    assert ranked[0].adjusted_score is not None
    assert ranked[0].adjusted_score < ranked[0].score


def test_low_scoring_internal_chunk_does_not_jump_past_good_external_chunk() -> None:
    intent = classify_query("What should I do if I clicked a phishing link?")
    results = [
        _result(
            rank=1,
            score=0.80,
            doc_id="pub_cisa_phishing_guidance",
            title="CISA Phishing Guidance",
            topic="phishing",
            authority_rank=2,
        ),
        _result(
            rank=2,
            score=0.60,
            doc_id="int_internal_security_escalation_matrix",
            title="Internal Security Escalation Matrix",
            topic="security_escalation",
            authority_rank=1,
        ),
    ]

    ranked = post_rank_results("What should I do if I clicked a phishing link?", intent, results)

    assert ranked[0].payload["doc_id"] == "pub_cisa_phishing_guidance"
    assert "internal_procedure_boost" not in ranked[1].ranking_reasons
    assert "target_internal_document_boost" not in ranked[1].ranking_reasons


def _result(
    rank: int,
    score: float,
    doc_id: str,
    title: str,
    topic: str,
    authority_rank: int,
    section: str = "Useful Section",
    text: str = "Useful employee action context.",
) -> SearchResult:
    return SearchResult(
        rank=rank,
        score=score,
        candidate_rank=rank,
        payload={
            "chunk_id": f"{doc_id}__chunk001",
            "doc_id": doc_id,
            "title": title,
            "source": f"{doc_id}.pdf",
            "section": section,
            "page_start": 1,
            "page_end": 1,
            "topic": topic,
            "confidentiality": "Internal" if authority_rank == 1 else "Public",
            "authority_rank": authority_rank,
            "text": text,
        },
    )
