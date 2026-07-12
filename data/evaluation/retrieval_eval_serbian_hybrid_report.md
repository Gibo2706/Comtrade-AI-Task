# Retrieval Evaluation Report

- Evaluated at: `2026-07-12T20:38:35Z`
- Dataset split: `custom`
- Dataset path: `data/evaluation/questions_serbian.jsonl`
- Dataset SHA-256: `040bd95995c4d7dc58d54ce78d6a27293919a2d9921476f0868cd0e3bd06dfbd`
- Dataset total questions: `11`
- Evaluated questions: `11`
- Retrieval mode: `hybrid`
- Total questions: `11`
- Supported denominator: `11`
- Unsupported diagnostic count: `0`

## Metrics

- `total_questions`: 11
- `supported_question_count`: 11
- `unsupported_question_count`: 0
- `supported_hit_at_1`: 1.0
- `supported_hit_at_3`: 1.0
- `supported_hit_at_5`: 1.0
- `supported_mrr`: 1.0
- `supported_expected_source_match_rate`: 1.0
- `page_labeled_supported_question_count`: 0
- `supported_expected_page_match_rate`: None
- `internal_preference_rate`: 1.0
- `unsupported_nonempty_retrieval_rate`: 0.0
- `unsupported_vector_score_question_count`: 0
- `unsupported_low_confidence_retrieval_rate`: None
- `unsupported_average_top_retrieval_score`: None
- `unsupported_average_top_adjusted_score`: None
- `unsupported_average_top_vector_similarity`: None
- `average_retrieval_latency_ms`: 243
- `p50_retrieval_latency_ms`: 131
- `p95_retrieval_latency_ms`: 1376
- `average_qdrant_search_ms`: 7
- `average_lexical_ms`: 73
- `average_hybrid_total_ms`: 243
- `expected_source_hit_at_1`: 1.0
- `expected_source_hit_at_3`: 1.0
- `expected_source_hit_at_5`: 1.0
- `mrr`: 1.0

## Metric denominators

- Hit@K is the fraction of supported questions whose expected source appears in the first K results.
- MRR is the mean reciprocal rank of the first expected source over supported questions only.
- Unsupported questions never enter source Hit@K or MRR; their retrieval signals are diagnostics only.
- Normalized lexical and RRF scores are ranking values, not calibrated confidence probabilities.

## Quality gates

- All configured gates passed.

## Per-question evidence

- `sr_phishing_link_001` behavior=`answer` expected_rank=`1` latency_ms=`1376`
- `sr_credentials_002` behavior=`answer` expected_rank=`1` latency_ms=`140`
- `sr_malware_003` behavior=`answer` expected_rank=`1` latency_ms=`145`
- `sr_lost_laptop_004` behavior=`answer` expected_rank=`1` latency_ms=`121`
- `sr_mfa_cyrillic_005` behavior=`answer` expected_rank=`1` latency_ms=`120`
- `sr_figma_006` behavior=`answer` expected_rank=`1` latency_ms=`130`
- `sr_license_007` behavior=`answer` expected_rank=`1` latency_ms=`131`
- `sr_access_008` behavior=`answer` expected_rank=`1` latency_ms=`138`
- `sr_p1_009` behavior=`answer` expected_rank=`1` latency_ms=`133`
- `sr_confidential_010` behavior=`answer` expected_rank=`1` latency_ms=`124`
- `sr_data_leak_011` behavior=`answer` expected_rank=`1` latency_ms=`122`
