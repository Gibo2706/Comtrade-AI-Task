import pytest


@pytest.mark.parametrize("request_type", ["software", "access", "security_incident"])
@pytest.mark.anyio
async def test_request_endpoint_stores_valid_requests(api_client_context, request_type: str) -> None:
    client, repository, _ = api_client_context

    response = await client.post(
        "/requests",
        json={
            "request_type": request_type,
            "requester_name": "Bogdan",
            "requester_email": "bogdan@example.com",
            "title": f"Request {request_type}",
            "description": "Need help from IT.",
            "priority": "normal",
            "metadata": {"source": "test"},
        },
    )
    body = response.json()
    stored = repository.get_business_request(body["request_id"])

    assert response.status_code == 200
    assert body["status"] == "submitted"
    assert stored is not None
    assert stored.request_type == request_type


@pytest.mark.anyio
async def test_request_endpoint_rejects_invalid_request_type(api_client_context) -> None:
    client, _, _ = api_client_context

    response = await client.post(
        "/requests",
        json={
            "request_type": "travel",
            "title": "Travel request",
            "description": "This should not be accepted.",
        },
    )

    assert response.status_code == 400


@pytest.mark.anyio
async def test_request_can_be_fetched_by_id(api_client_context) -> None:
    client, _, _ = api_client_context
    create_response = await client.post(
        "/requests",
        json={
            "request_type": "software",
            "title": "Request non-standard software: Figma",
            "description": "Need Figma for UI design prototype work.",
            "priority": "normal",
            "metadata": {"software_name": "Figma"},
        },
    )
    request_id = create_response.json()["request_id"]

    response = await client.get(f"/requests/{request_id}")
    body = response.json()

    assert response.status_code == 200
    assert body["id"] == request_id
    assert body["metadata"] == {"software_name": "Figma"}
