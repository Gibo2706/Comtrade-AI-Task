# Architecture Diagram Gallery

This gallery is the canonical visual map of the implemented Enterprise Knowledge
Assistant. It follows a lightweight C4-style progression: begin with context and
major containers, then open only the dynamic or trust-boundary view needed for the
current discussion. The diagrams describe the current repository; they do not add
production capabilities that the code does not implement.

## Visual language

| Style | Meaning |
|---|---|
| Dark | Human actor or untrusted user boundary |
| Blue | Application/API/orchestration component |
| Green | Deterministic processing or retrieval/evaluation step |
| Orange | Decision, guard, CAS, or quality gate |
| Purple | Persisted or indexed data |
| Red dashed | Configured external service or separately approved data boundary |
| Solid arrow | Normal control/data flow |
| Dotted arrow | Optional dependency, offline linkage, or explicitly approved transfer |

## 1. Presentation overview

Use this image in the README, opening slide, and first minute of the defense. It
connects the three parts of the assignment: prepare knowledge, answer with RAG, and
measure quality.

![Architecture overview](assets/architecture-overview.svg)

[Mermaid source](diagrams/architecture-overview.mmd)

## 2. System context

Use this view to explain who operates the system, what remains inside the repository
boundary, and which configured services may receive questions or document text.

![System context](assets/system-context.svg)

[Mermaid source](diagrams/system-context.mmd)

## 3. Component map

Use this as the code-navigation view. It maps `app/`, `src/api/`, generation,
retrieval, storage, external providers, and evaluation without pretending that the
demo is a distributed microservice platform.

![System components](assets/system-components.svg)

[Mermaid source](diagrams/system-components.mmd)

## 4. Offline knowledge preparation

This is the answer to “how did you prepare the knowledge base?” It shows manifest
governance, page extraction, cleaning, section-aware chunking, metadata/enrichment,
artifact validation, lexical indexing, and the optional embedding/Qdrant branch.

![Offline knowledge pipeline](assets/offline-knowledge-pipeline.svg)

[Mermaid source](diagrams/offline-knowledge-pipeline.mmd)

## 5. Online chat-first RAG sequence

This sequence is the canonical request walkthrough: persisted role history, narrow
input security, Serbian query expansion, retrieval alternatives, evidence selection,
hidden response modes, real SSE deltas, final validation, atomic persistence, error
semantics, and background compaction.

![Online RAG request sequence](assets/online-rag-request-flow.svg)

[Mermaid source](diagrams/online-rag-request-flow.mmd)

## 6. Conversation memory lifecycle

This view separates the full transcript, non-citable summary, unsummarized role tail,
and expiring server-owned dialogue state. It also shows why compaction cannot corrupt
or block an already completed response.

![Conversation memory lifecycle](assets/conversation-memory-lifecycle.svg)

[Mermaid source](diagrams/conversation-memory-lifecycle.mmd)

## 7. Evaluation pipeline

Use this view to explain why retrieval metrics, DeepEval semantic metrics, exact
response contracts, and human error analysis are complementary rather than competing
definitions of quality.

![Evaluation pipeline](assets/evaluation-pipeline.svg)

[Mermaid source](diagrams/evaluation-pipeline.mmd)

## 8. Security and trust boundaries

This view distinguishes policy truth, workflow truth, and user-reported facts. It
also makes the external generation/judge data boundaries and the prototype's explicit
authentication, ACL, scanning, and tamper-protection non-goals visible.

![Security trust boundaries](assets/security-trust-boundaries.svg)

[Mermaid source](diagrams/security-trust-boundaries.mmd)

## Regeneration

The rendered SVG files are reproducible, source-derived documentation artifacts generated from the
Mermaid sources with the shared theme in
[`mermaid-config.json`](diagrams/mermaid-config.json). Use Node.js 18 or newer and run:

```bash
nvm use 20
scripts/render_diagrams.sh
```

The renderer pins Mermaid CLI `11.15.0`, requires a system Chrome/Chromium binary (or
an explicit `PUPPETEER_EXECUTABLE_PATH`), and supports `MMDC_BIN=/path/to/mmdc` for an
already installed CLI. Commit both a changed `.mmd` source and its corresponding
`.svg` output. Exact SVG bytes can still vary with browser/font versions; the Mermaid
source is the semantic source of truth.
