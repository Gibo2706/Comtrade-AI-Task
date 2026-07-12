# Knowledge Preparation

## Objective

The offline knowledge pipeline converts a small, curated PDF corpus into a validated JSONL chunk dataset and, when external dependencies are available, a Qdrant vector index. Its contract is to preserve document and page provenance so the online answer path can produce browser-safe source cards and request-local citations.

The pipeline is intentionally separate from question answering. It does not call the answer LLM, create conversations, or write application records.

See the rendered [offline knowledge preparation
diagram](assets/offline-knowledge-pipeline.svg) and its surrounding explanation in the
[diagram gallery](DIAGRAMS.md#4-offline-knowledge-preparation).

## Current corpus snapshot

The checked-in ingestion report at `data/processed/ingestion_report.json` records the following corpus:

| Measure | Recorded value |
| --- | ---: |
| Documents | 14 |
| Public documents | 10 |
| Synthetic-internal documents | 4 |
| Pages | 333 |
| Chunks | 279 |
| Failed documents | 0 |
| Chunks missing required metadata | 0 |
| Empty extracted pages | 0 |
| Average chunk length | 3,229.75 characters |
| Minimum observed chunk length | 587 characters |
| Maximum observed chunk length | 3,588 characters |

The `synthetic_internal` label is a provenance requirement, not cosmetic metadata. Those four PDFs and their Markdown source files are fabricated demonstration policies. They must not be represented as real company policy or used as operational authority outside this demo.

## Source and manifest contract

`data/raw/manifest.json` is the source of truth for corpus membership. Every entry must provide:

- `doc_id`
- `title`
- `filename`
- `source_type`
- `source_url`
- `business_domain`
- `topic`
- `department`
- `confidentiality`
- `document_type`
- `language`
- `expected_use`

Document IDs must be unique. Each referenced file must exist, use a `.pdf` suffix, and begin with the `%PDF-` header. Local synthetic source URLs may point to the repository Markdown used to generate a PDF; version, effective-date, and audience fields are read from that source when present.

Manifest validation is structural and local. It does not establish legal authority, currentness, accessibility conformance, malware safety, or factual correctness. Source review remains an operator responsibility.

## Processing stages

### 1. PDF extraction

`src.ingestion.pdf_loader` opens each PDF with PyMuPDF and extracts sorted text page by page. Page numbers are converted to one-based values immediately and remain attached to the text through chunk creation.

The pipeline is text-based. It has no OCR path for image-only pages and does not attempt to reconstruct complex tables, figures, annotations, or original visual layout.

### 2. Cleaning and section detection

The cleaner normalizes line endings and spaces, repairs word hyphenation across line breaks, preserves structured list lines, and uses a deterministic heuristic to remove short lines repeated near page headers or footers. Paragraph boundaries are then reconstructed.

Section detection annotates pages and supplies a section path. Chunk creation re-evaluates the best section from the chunk text so that the final metadata is useful even when a page contains several logical sections.

These are deterministic heuristics, not document-understanding models. Operators should inspect `sample_chunks.md` and the reports after changing the corpus or extraction dependency.

### 3. Chunking

The checked-in configuration is:

| Constant | Value | Meaning |
| --- | ---: | --- |
| `MIN_CHARS` | 1,800 | Minimum accumulated size before the next block may trigger a flush |
| `MAX_CHARS` | 3,500 | Soft target used for paragraph/sentence splitting and flush decisions |
| `OVERLAP_CHARS` | 400 | Soft trailing-context target between adjacent chunks |

These values are **soft thresholds**, not guaranteed output bounds:

- A chunk flushes only after its accumulated length has reached 1,800 characters and adding the next block would exceed 3,500.
- A paragraph longer than 3,500 characters is split at sentence boundaries when possible; a single oversized sentence is not forcibly sliced.
- Overlap retains whole trailing blocks until their combined length reaches at least 400 characters, so it is not an exact 400-character window.
- A final tail shorter than 500 characters may be merged with the preceding chunk.
- Separators and full-block overlap can make the rendered chunk longer than 3,500 characters. The recorded maximum of 3,588 is therefore expected, not a validation failure.
- Short documents or final tails can remain below 1,800 characters. The recorded minimum is 587.

Chunk IDs are deterministic within a document and begin with the document ID and one-based starting page. Each chunk stores `page_start` and `page_end`; overlapping chunks may legitimately cover the same page range.

### 4. Metadata and identity

Every emitted chunk must contain the required identity and retrieval fields, including:

- chunk and document IDs;
- source filename and URL;
- title, section, and section path;
- one-based page range;
- domain, topic, department, and audience;
- confidentiality, document type, source type, and authority rank;
- version, effective date, and language;
- normalized-text SHA-256 `content_hash`;
- ingestion timestamp and chunk text.

Authority rank is a deterministic retrieval preference: internal-confidentiality material receives rank 1, official NIST/CISA/EU sources receive rank 2, and other sources receive rank 3. It is not an authorization decision or an independent guarantee that a statement is correct.

The content hash normalizes whitespace before hashing. It supports content identity checks, while `ingested_at` records the run time and can change across otherwise equivalent runs.

### 5. Deterministic enrichment

`src.ingestion.enrich_chunks` assigns or refines:

- topic-specific subtopics;
- a chunk type such as `procedure`, `policy_content`, `reference`, `front_matter`, or `table_of_contents`;
- retrieval priority (`high`, `normal`, or `low`).

The enrichment rules are code-based and deterministic. Before writing, the process verifies that chunk ID, content hash, page range, document/source identity, title, and text are unchanged. A backup of the pre-enrichment JSONL is created if it does not already exist.

Enrichment labels improve filtering and ranking; they do not alter the underlying evidence and should not be treated as a learned classification score.

### 6. Output validation and reports

The ingestion run rejects duplicate chunk IDs and validates required metadata, non-empty text, positive page numbers, ordered page ranges, and content hashes. It writes:

- `data/processed/chunks.jsonl`
- `data/processed/ingestion_report.json`
- `data/processed/ingestion_report.md`
- `data/processed/sample_chunks.md`

The enrichment run additionally writes:

- `data/processed/chunks.backup_before_subtopic_enrichment.jsonl`
- `data/processed/enrichment_report.json`
- `data/processed/enrichment_report.md`

If an individual PDF fails extraction, the ingestion report records the failure and continues with other documents. Manifest validation failures, duplicate chunk IDs, or invalid emitted chunks fail the run. A non-empty failed-document list must be treated as an incomplete corpus, even if other artifacts were written.

### 7. Optional vector indexing

`src.vectorstore.indexer` loads and validates `chunks.jsonl`, embeds text in batches, creates or verifies the configured Qdrant collection, and upserts vectors with the full chunk payload. The index uses cosine distance and records provider, model, dimensions, counts, failures, usage, timestamps, and duration in:

- `data/index/indexing_report.json`
- `data/index/indexing_report.md`

The repository contains a historical report for 279 indexed chunks with 1,536-dimensional `text-embedding-3-small` vectors and no recorded failures. That report describes its original run only. Later live validation confirmed the current collection is green with 279 stored vectors, the expected dimensions and cosine distance, and valid sample citation metadata. No reindex was required. Current vector/hybrid split reports measure retrieval quality separately from this infrastructure check.

Indexing calls an external embeddings API and can incur cost. `RECREATE_COLLECTION` controls destructive collection recreation; keep it disabled unless a deliberate full rebuild is intended and the target collection is confirmed.

## Reproduction commands

Run commands from the repository root with the project virtual environment:

```bash
.venv/bin/python -m src.ingestion.pipeline
.venv/bin/python -m src.ingestion.enrich_chunks
.venv/bin/python -m src.vectorstore.indexer
```

The first two commands are local data transformations. The indexing command requires configured embedding credentials, network access to the embedding endpoint, and a reachable Qdrant service. It may incur external API cost.

Before re-indexing, review:

```bash
git diff -- data/raw/manifest.json data/processed/chunks.jsonl
.venv/bin/python -m compileall -q src
```

After ingestion and enrichment, verify the recorded counts and failure fields rather than relying only on process exit status. After indexing, verify that `total_chunks_loaded`, `total_chunks_indexed`, and the collection point count agree and that `failed_chunks` is empty.

## Relationship to online retrieval

The prepared `chunks.jsonl` is the shared evidence artifact:

- lexical mode builds and caches a local BM25-style index directly from it;
- vector indexing stores its text embeddings and payloads in Qdrant;
- hybrid mode queries both sources and fuses their ranks;
- source cards resolve the chunk `doc_id` back through the manifest to a repository PDF.

Updating the JSONL automatically invalidates the in-process lexical cache on a later request. It does **not** automatically update Qdrant. After any corpus, chunk, or enrichment change, vector and hybrid modes remain stale until indexing completes successfully.

## Data integrity and change control

For a reviewable corpus change:

1. Add or update the source and manifest entry with truthful provenance.
2. Review document licensing, classification, and whether sending its content to the embeddings/LLM endpoint is permitted.
3. Run ingestion and inspect failed documents, page counts, missing metadata, sample chunks, and the diff.
4. Run enrichment and confirm the identity-preservation check and distributions.
5. Re-run development retrieval evaluation before inspecting holdout outcomes.
6. Re-index only against the intended Qdrant collection and confirm count parity.
7. Run holdout retrieval evaluation. Run DeepEval answer evaluation only with a
   verified API and a judge endpoint approved to receive selected chunk text.
8. Record the dataset hash, chunk hash, revision, dirty-tree status, configuration, and external dependency status with the results.

Do not edit generated chunk text or report metrics by hand to make evaluation results pass. Fix the source, deterministic preparation logic, retrieval logic, or evaluation methodology and regenerate the evidence.

## Limitations and risks

- Public URLs can change or disappear; the repository snapshot does not provide an automated freshness or upstream checksum monitor.
- Synthetic-internal documents intentionally improve demo coverage and can create unrealistic authority impressions unless their provenance remains visible.
- The corpus is English and narrowly focused on enterprise IT and security; it is not a general company knowledge base.
- Extraction quality depends on the PDF text layer and PyMuPDF behavior.
- Chunk boundaries can separate related material or combine unrelated material despite overlap and section metadata.
- Rule-based enrichment can misclassify new language that was not represented when the rules were written.
- A successful embedding/indexing report does not prove Qdrant is currently reachable or synchronized.
- The pipeline has no incremental update transaction spanning JSONL, Qdrant, evaluation artifacts, and deployment. Operators must coordinate those steps.
- Manifest confidentiality and authority fields are metadata for retrieval. They do not enforce user-level access.
