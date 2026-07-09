from src.retrieval.smoke_tests import SMOKE_TESTS


def test_smoke_tests_cover_expected_queries() -> None:
    queries = {case.query for case in SMOKE_TESTS}

    assert len(SMOKE_TESTS) == 7
    assert "What should I do if I clicked a phishing link?" in queries
    assert "How do I request non-standard software?" in queries
    assert "Who approves admin access to production systems?" in queries
    assert "What are P1 and P2 incidents?" in queries
    assert "What should I do if my laptop is stolen?" in queries
    assert "How is confidential data classified?" in queries
    assert "What should I do if I lost my MFA device?" in queries


def test_smoke_tests_have_expected_strong_sources() -> None:
    by_name = {case.name: case for case in SMOKE_TESTS}

    assert by_name["phishing_clicked_link"].expected_strong_sources == (
        "int_internal_security_escalation_matrix",
    )
    assert by_name["non_standard_software_request"].expected_strong_sources == (
        "int_internal_software_request_process",
    )
    assert by_name["lost_mfa_device"].expected_strong_sources == (
        "int_internal_it_service_catalog",
        "int_internal_security_escalation_matrix",
    )
