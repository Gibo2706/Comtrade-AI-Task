import re
import stat
import xml.etree.ElementTree as ET
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FILES = (
    "docs/ARCHITECTURE.md",
    "docs/DIAGRAMS.md",
    "docs/KNOWLEDGE_PREPARATION.md",
    "docs/EVALUATION.md",
    "docs/EVALUATION_RESULTS.md",
    "docs/DEMO_SCRIPT.md",
    "docs/DEFENSE_GUIDE.md",
    "docs/SUBMISSION_CHECKLIST.md",
    "docs/diagrams/mermaid-config.json",
    "scripts/render_diagrams.sh",
    ".github/workflows/ci.yml",
)
DIAGRAM_STEMS = (
    "architecture-overview",
    "system-context",
    "system-components",
    "offline-knowledge-pipeline",
    "online-rag-request-flow",
    "conversation-memory-lifecycle",
    "evaluation-pipeline",
    "security-trust-boundaries",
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


def test_canonical_mermaid_sources_have_supported_balanced_structure() -> None:
    actual_stems = tuple(
        path.stem for path in sorted((PROJECT_ROOT / "docs/diagrams").glob("*.mmd"))
    )
    assert set(actual_stems) == set(DIAGRAM_STEMS)

    for stem in DIAGRAM_STEMS:
        path = PROJECT_ROOT / "docs/diagrams" / f"{stem}.mmd"
        content = path.read_text(encoding="utf-8")
        lines = [line.strip() for line in content.splitlines() if line.strip()]

        assert any(line.startswith("accTitle:") for line in lines), path
        assert any(line.startswith("accDescr:") for line in lines), path
        if lines[0].startswith("flowchart "):
            assert sum(line.startswith("subgraph ") for line in lines) == sum(
                line == "end" for line in lines
            ), path
            assert "-->" in content, path
            continue
        assert lines[0] == "sequenceDiagram", path
        block_count = sum(
            line.startswith(("alt ", "par ", "loop ", "opt ", "critical "))
            for line in lines
        )
        assert block_count == sum(line == "end" for line in lines), path
        assert "->>" in content, path


def test_each_mermaid_source_has_accessible_rendered_svg() -> None:
    namespace = "{http://www.w3.org/2000/svg}"
    for stem in DIAGRAM_STEMS:
        svg_path = PROJECT_ROOT / "docs/assets" / f"{stem}.svg"
        root = ET.parse(svg_path).getroot()

        assert root.tag == f"{namespace}svg", svg_path
        assert root.find(f"{namespace}title") is not None, svg_path
        assert root.find(f"{namespace}desc") is not None, svg_path
        assert root.attrib.get("role") == "graphics-document document", svg_path


def test_diagram_renderer_is_executable_and_pinned() -> None:
    script_path = PROJECT_ROOT / "scripts/render_diagrams.sh"
    content = script_path.read_text(encoding="utf-8")

    assert script_path.stat().st_mode & stat.S_IXUSR
    assert 'MERMAID_CLI_VERSION="${MERMAID_CLI_VERSION:-11.15.0}"' in content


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
