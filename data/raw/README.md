# Raw Knowledge Base

This directory is the governed source boundary for the Enterprise IT and Security Knowledge Assistant. Application code lives outside this directory; ingestion reads the manifest and source files here to produce the canonical processed knowledge artifact.

## Structure

```text
data/raw/
  public/       # ten public-source PDFs
  internal/     # four synthetic internal procedures as Markdown and PDF
  manifest.json # stable identity, source, authority, topic, and confidentiality metadata
```

Public sources cover incident response, phishing, ransomware, remote access, authentication and MFA, data classification, access management, software requests, service desk SLAs, and IT onboarding. The four internal documents use the fictional company name Comtrade Demo Enterprise and are explicitly marked as synthetic internal content.

`manifest.json` is the allow-list used by ingestion and source serving. Source endpoints must never resolve arbitrary paths outside the listed `public/` and `internal/` files.

Treat raw files and stable document IDs as immutable unless a controlled document refresh is intended. After a source change, run ingestion validation, review the reports and sample chunks, then deliberately rebuild dependent indexes. See [Knowledge preparation](../../docs/KNOWLEDGE_PREPARATION.md).
