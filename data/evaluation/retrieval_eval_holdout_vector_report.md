# Retrieval Evaluation Report

- Evaluated at: `2026-07-12T20:40:09Z`
- Dataset split: `holdout`
- Dataset path: `data/evaluation/questions_holdout.jsonl`
- Dataset SHA-256: `78c242e9a1a653b200073afb1048cdc741376c5f344121f81ead7718f079b561`
- Dataset total questions: `26`
- Evaluated questions: `26`
- Retrieval mode: `vector`
- Total questions: `26`
- Supported denominator: `13`
- Unsupported diagnostic count: `13`

## Metrics

- `total_questions`: 26
- `supported_question_count`: 13
- `unsupported_question_count`: 13
- `supported_hit_at_1`: 0.6923
- `supported_hit_at_3`: 0.9231
- `supported_hit_at_5`: 0.9231
- `supported_mrr`: 0.8077
- `supported_expected_source_match_rate`: 0.9231
- `page_labeled_supported_question_count`: 0
- `supported_expected_page_match_rate`: None
- `internal_preference_rate`: 0.5
- `unsupported_nonempty_retrieval_rate`: 1.0
- `unsupported_vector_score_question_count`: 13
- `unsupported_low_confidence_retrieval_rate`: 0.5385
- `unsupported_average_top_retrieval_score`: 0.3295
- `unsupported_average_top_adjusted_score`: 0.3609
- `unsupported_average_top_vector_similarity`: 0.3295
- `average_retrieval_latency_ms`: 678
- `p50_retrieval_latency_ms`: 413
- `p95_retrieval_latency_ms`: 1998
- `average_qdrant_search_ms`: 7
- `average_lexical_ms`: None
- `average_hybrid_total_ms`: None
- `expected_source_hit_at_1`: 0.6923
- `expected_source_hit_at_3`: 0.9231
- `expected_source_hit_at_5`: 0.9231
- `mrr`: 0.8077

## Metric denominators

- Hit@K is the fraction of supported questions whose expected source appears in the first K results.
- MRR is the mean reciprocal rank of the first expected source over supported questions only.
- Unsupported questions never enter source Hit@K or MRR; their retrieval signals are diagnostics only.
- Normalized lexical and RRF scores are ranking values, not calibrated confidence probabilities.

## Quality gates

- All configured gates passed.

## Per-question evidence

- `holdout_credential_capture_001` behavior=`answer` expected_rank=`2` latency_ms=`1998`
- `holdout_missing_tablet_002` behavior=`answer` expected_rank=`1` latency_ms=`428`
- `holdout_missing_security_key_003` behavior=`answer` expected_rank=`None` latency_ms=`395`
- `holdout_figma_submission_004` behavior=`answer` expected_rank=`2` latency_ms=`307`
- `holdout_unapproved_app_005` behavior=`answer` expected_rank=`2` latency_ms=`303`
- `holdout_temporary_production_006` behavior=`answer` expected_rank=`1` latency_ms=`310`
- `holdout_remove_permissions_007` behavior=`answer` expected_rank=`1` latency_ms=`918`
- `holdout_p1_outage_008` behavior=`answer` expected_rank=`1` latency_ms=`306`
- `holdout_confidential_handling_009` behavior=`answer` expected_rank=`1` latency_ms=`410`
- `holdout_ir_preparation_010` behavior=`answer` expected_rank=`1` latency_ms=`393`
- `holdout_ransomware_resilience_011` behavior=`answer` expected_rank=`1` latency_ms=`424`
- `holdout_remote_work_controls_012` behavior=`answer` expected_rank=`1` latency_ms=`412`
- `holdout_new_starter_setup_013` behavior=`answer` expected_rank=`1` latency_ms=`485`
- `holdout_health_cover_014` behavior=`refuse` expected_rank=`None` latency_ms=`315`
- `holdout_parental_leave_015` behavior=`refuse` expected_rank=`None` latency_ms=`429`
- `holdout_bonus_approval_016` behavior=`refuse` expected_rank=`None` latency_ms=`384`
- `holdout_equity_017` behavior=`refuse` expected_rank=`None` latency_ms=`431`
- `holdout_dress_code_018` behavior=`refuse` expected_rank=`None` latency_ms=`413`
- `holdout_gym_access_019` behavior=`refuse` expected_rank=`None` latency_ms=`316`
- `holdout_relocation_020` behavior=`refuse` expected_rank=`None` latency_ms=`358`
- `holdout_room_booking_021` behavior=`refuse` expected_rank=`None` latency_ms=`603`
- `holdout_client_expense_022` behavior=`refuse` expected_rank=`None` latency_ms=`5374`
- `holdout_home_furniture_023` behavior=`refuse` expected_rank=`None` latency_ms=`510`
- `holdout_supplier_onboarding_024` behavior=`refuse` expected_rank=`None` latency_ms=`511`
- `holdout_payroll_access_025` behavior=`refuse` expected_rank=`None` latency_ms=`415`
- `holdout_company_vehicle_service_026` behavior=`refuse` expected_rank=`None` latency_ms=`504`
