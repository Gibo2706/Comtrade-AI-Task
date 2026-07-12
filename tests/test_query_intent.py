from src.retrieval.query_intent import classify_query


def test_phishing_clicked_link_is_security_incident() -> None:
    intent = classify_query("What should I do if I clicked a phishing link?")

    assert intent.query_type == "security_incident"
    assert intent.prefer_internal is True
    assert intent.is_procedural is True
    assert intent.is_incident_or_security_action is True
    assert "phishing" in intent.detected_topics
    assert "security_escalation" in intent.detected_topics


def test_non_standard_software_request_is_software_request() -> None:
    intent = classify_query("How do I request non-standard software?")

    assert intent.query_type == "software_request"
    assert intent.prefer_internal is True
    assert intent.is_request_or_approval is True
    assert "software_request" in intent.detected_topics


def test_admin_access_approval_is_access_request() -> None:
    intent = classify_query("Who approves admin access to production systems?")

    assert intent.query_type == "access_request"
    assert intent.prefer_internal is True
    assert intent.is_request_or_approval is True
    assert "access_request" in intent.detected_topics


def test_p1_p2_sla_is_service_desk_sla() -> None:
    intent = classify_query("What are P1 and P2 incidents?")

    assert intent.query_type == "service_desk_sla"
    assert intent.prefer_internal is True
    assert "it_service_catalog" in intent.detected_topics
    assert "service_desk_sla" in intent.detected_topics


def test_lost_and_stolen_device_queries_are_security_incidents() -> None:
    queries = (
        "What should I do if my laptop is stolen?",
        "I lost my company phone, what now?",
        "My work device was stolen",
        "I think someone stole my laptop; I lost it now.",
    )

    for query in queries:
        intent = classify_query(query)

        assert intent.query_type == "security_incident"
        assert intent.prefer_internal is True
        assert intent.is_procedural is True
        assert intent.is_incident_or_security_action is True
        assert "security_escalation" in intent.detected_topics


def test_unexpected_mfa_prompt_is_a_security_incident() -> None:
    intent = classify_query("I received an unexpected MFA prompt.")

    assert intent.query_type == "security_incident"
    assert intent.prefer_internal is True
    assert intent.is_procedural is True
    assert intent.is_incident_or_security_action is True
    assert "security_escalation" in intent.detected_topics
    assert "mfa_authentication" in intent.detected_topics


def test_general_phishing_definition_does_not_prefer_internal() -> None:
    intent = classify_query("What is phishing?")

    assert intent.query_type in {"general_reference", "policy_reference"}
    assert intent.prefer_internal is False
    assert intent.is_procedural is False
    assert "phishing" in intent.detected_topics


def test_incident_signals_take_precedence_over_software_and_access_words() -> None:
    queries = (
        "I tried to install malware on my laptop.",
        "I need access because my credentials were stolen.",
    )

    for query in queries:
        intent = classify_query(query)

        assert intent.query_type == "security_incident"
        assert intent.is_incident_or_security_action is True
        assert "security_escalation" in intent.detected_topics
