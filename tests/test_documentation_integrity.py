import re
import xml.etree.ElementTree as ET
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FILES = (
    "docs/ARCHITECTURE.md",
    "docs/KNOWLEDGE_PREPARATION.md",
    "docs/EVALUATION.md",
    "docs/EVALUATION_RESULTS.md",
    "docs/DEMO_SCRIPT.md",
    "docs/DEFENSE_GUIDE.md",
    "docs/SUBMISSION_CHECKLIST.md",
    "docs/diagrams/offline-knowledge-pipeline.mmd",
    "docs/diagrams/online-rag-request-flow.mmd",
    "docs/diagrams/system-components.mmd",
    "docs/assets/architecture-overview.svg",
    ".github/workflows/ci.yml",
)
MARKDOWN_LINK = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")


def test_required_release_documentation_exists() -> None:
    missing = [path for path in REQUIRED_FILES if not (PROJECT_ROOT / path).is_file()]

    assert missing == []


def test_local_markdown_links_resolve() -> None:
    markdown_files = [PROJECT_ROOT / "README.md", *sorted((PROJECT_ROOT / "docs").glob("*.md"))]
    broken: list[str] = []
    for markdown_path in markdown_files:
        content = markdown_path.read_text(encoding="utf-8")
        for raw_target in MARKDOWN_LINK.findall(content):
            target = raw_target.strip().strip("<>").split("#", 1)[0]
            if not target or target.startswith(("http://", "https://", "mailto:")):
                continue
            resolved = (markdown_path.parent / target).resolve()
            if not resolved.exists():
                broken.append(f"{markdown_path.relative_to(PROJECT_ROOT)} -> {target}")

    assert broken == []


def test_mermaid_sources_have_balanced_flowchart_structure() -> None:
    for path in sorted((PROJECT_ROOT / "docs/diagrams").glob("*.mmd")):
        content = path.read_text(encoding="utf-8")
        lines = [line.strip() for line in content.splitlines() if line.strip()]

        assert lines[0].startswith("flowchart "), path
        assert sum(line.startswith("subgraph ") for line in lines) == sum(
            line == "end" for line in lines
        ), path
        assert "-->" in content, path


def test_architecture_svg_is_well_formed_and_has_accessible_text() -> None:
    svg_path = PROJECT_ROOT / "docs/assets/architecture-overview.svg"
    root = ET.parse(svg_path).getroot()
    namespace = "{http://www.w3.org/2000/svg}"

    assert root.tag == f"{namespace}svg"
    assert root.find(f"{namespace}title") is not None
    assert root.find(f"{namespace}desc") is not None


def test_public_release_docs_do_not_contain_workstation_paths() -> None:
    paths = [
        PROJECT_ROOT / "README.md",
        *sorted((PROJECT_ROOT / "docs").rglob("*")),
        PROJECT_ROOT / "data/processed/enrichment_report.json",
        PROJECT_ROOT / "data/processed/enrichment_report.md",
    ]
    leaked = [
        str(path.relative_to(PROJECT_ROOT))
        for path in paths
        if path.is_file() and "/home/" in path.read_text(encoding="utf-8")
    ]

    assert leaked == []
