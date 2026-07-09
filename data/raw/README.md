# Raw Knowledge Base

This folder contains the raw knowledge base for a future Enterprise IT & Security Knowledge Assistant.

It intentionally contains only source documents and metadata. It does not contain a RAG system, application code, embeddings, vector database configuration, chunking logic, retrieval logic, evaluation code, FastAPI, or Streamlit.

## Folder Structure

```text
data/
  raw/
    public/
    internal/
    manifest.json
    README.md
```

## Contents

- `public/` contains public PDF documents downloaded from official or preferred public sources.
- `internal/` contains synthetic internal Comtrade Demo Enterprise documents as Markdown sources and generated PDFs.
- `manifest.json` describes every document with stable IDs, filenames, source information, topics, departments, confidentiality, document type, language, and expected use.

## Public Documents

The public documents cover incident response, phishing, ransomware, remote access and BYOD, authentication and MFA, data classification, access management, software request procedures, service desk SLAs, and IT onboarding.

Each public PDF was checked locally to confirm that:

- the file exists,
- the file is not empty,
- the file is identified as a PDF document,
- the file starts with the `%PDF-` header.

## Synthetic Internal Documents

The internal documents use the fictional company name Comtrade Demo Enterprise and are marked with `confidentiality: Internal` in the manifest.

Each internal document has:

- a Markdown source file,
- a generated PDF file,
- version information,
- an effective date in 2026,
- an owner,
- an audience,
- headings,
- procedural sections,
- tables where useful,
- realistic request, escalation, or approval details.

The internal PDFs were rendered as A4 documents and checked locally to confirm valid PDF headers and page counts in the expected 4 to 8 page range.

## Intended Future Use

This raw knowledge base is prepared so a later project can add ingestion, parsing, chunking, embeddings, retrieval, evaluation, and an application interface. Those later steps should treat this folder as immutable source material unless a document refresh is explicitly required.
