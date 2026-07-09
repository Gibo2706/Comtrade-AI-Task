from pathlib import Path

from src.ingestion.manifest import load_manifest, validate_manifest_files


def test_manifest_loads_all_documents() -> None:
    documents = load_manifest(Path("data/raw/manifest.json"), Path("data/raw"))

    assert len(documents) == 14
    assert len({document.doc_id for document in documents}) == 14


def test_manifest_filenames_exist_and_are_pdfs() -> None:
    documents = load_manifest(Path("data/raw/manifest.json"), Path("data/raw"))

    assert validate_manifest_files(documents, Path("data/raw")) == []
