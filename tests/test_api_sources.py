import pytest
from fastapi import HTTPException

from src.api.app import create_app
from src.api.routes.sources import _pdf_path_from_manifest, source_pdf, source_pdf_head


@pytest.mark.anyio
async def test_source_pdf_serves_valid_internal_document() -> None:
    response = await source_pdf("int_internal_security_escalation_matrix")

    assert response.status_code == 200
    assert response.media_type == "application/pdf"
    assert response.filename == "internal_security_escalation_matrix.pdf"
    assert "inline" in response.headers["content-disposition"]


@pytest.mark.anyio
async def test_source_pdf_serves_valid_public_document() -> None:
    response = await source_pdf("pub_cisa_phishing_guidance")

    assert response.status_code == 200
    assert response.media_type == "application/pdf"
    assert response.filename == "cisa_phishing_guidance.pdf"
    assert "inline" in response.headers["content-disposition"]


@pytest.mark.anyio
async def test_source_pdf_head_serves_valid_internal_document() -> None:
    response = await source_pdf_head("int_internal_security_escalation_matrix")

    assert response.status_code == 200
    assert response.media_type == "application/pdf"
    assert "inline" in response.headers["content-disposition"]


@pytest.mark.anyio
async def test_source_pdf_head_serves_valid_public_document() -> None:
    response = await source_pdf_head("pub_cisa_phishing_guidance")

    assert response.status_code == 200
    assert response.media_type == "application/pdf"
    assert "inline" in response.headers["content-disposition"]


@pytest.mark.anyio
async def test_source_pdf_unknown_doc_id_returns_404() -> None:
    with pytest.raises(HTTPException) as exc_info:
        await source_pdf("unknown_doc")

    assert exc_info.value.status_code == 404


@pytest.mark.anyio
async def test_source_pdf_head_unknown_doc_id_returns_404() -> None:
    with pytest.raises(HTTPException) as exc_info:
        await source_pdf_head("unknown_doc")

    assert exc_info.value.status_code == 404


@pytest.mark.anyio
async def test_source_pdf_rejects_path_traversal() -> None:
    with pytest.raises(HTTPException) as exc_info:
        await source_pdf("..%2F.env")

    assert exc_info.value.status_code == 400


@pytest.mark.anyio
async def test_source_pdf_head_rejects_path_traversal() -> None:
    with pytest.raises(HTTPException) as exc_info:
        await source_pdf_head("..%2F.env")

    assert exc_info.value.status_code == 400


@pytest.mark.anyio
async def test_source_metadata_returns_pdf_url(api_client_context) -> None:
    client, _, _ = api_client_context

    response = await client.get("/sources/int_internal_security_escalation_matrix/metadata")
    body = response.json()

    assert response.status_code == 200
    assert body["doc_id"] == "int_internal_security_escalation_matrix"
    assert body["filename"] == "internal/internal_security_escalation_matrix.pdf"
    assert body["pdf_url"].endswith(
        "/sources/int_internal_security_escalation_matrix/pdf"
    )


@pytest.mark.anyio
async def test_source_endpoint_does_not_serve_arbitrary_files(api_client_context) -> None:
    client, _, _ = api_client_context

    response = await client.get("/sources/.env/pdf")

    assert response.status_code in {400, 404}


def test_manifest_filename_cannot_escape_raw_root() -> None:
    assert _pdf_path_from_manifest({"filename": "../.env"}) is None


def test_source_pdf_head_route_is_registered() -> None:
    app = create_app()
    methods_for_path = [
        route.methods
        for route in app.routes
        if getattr(route, "path", "") == "/sources/{doc_id}/pdf"
    ]

    assert any(methods and "HEAD" in methods for methods in methods_for_path)
