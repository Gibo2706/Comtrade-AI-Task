# Retrieval Evaluation Report

- Evaluated at: `2026-07-10T16:54:21Z`
- Dataset split: `development`
- Dataset path: `data/evaluation/questions_development.jsonl`
- Dataset SHA-256: `d073cc9867c255f14a9bd10c416e2f037949b50742c22586f46c02e7719b49e0`
- Dataset total questions: `40`
- Evaluated questions: `40`
- Retrieval mode: `lexical`
- Total questions: `40`
- Supported denominator: `30`
- Unsupported diagnostic count: `10`

## Metrics

- `total_questions`: 40
- `supported_question_count`: 30
- `unsupported_question_count`: 10
- `supported_hit_at_1`: 0.7333
- `supported_hit_at_3`: 0.9
- `supported_hit_at_5`: 0.9
- `supported_mrr`: 0.8
- `supported_expected_source_match_rate`: 0.9
- `page_labeled_supported_question_count`: 0
- `supported_expected_page_match_rate`: None
- `internal_preference_rate`: 0.8095
- `unsupported_nonempty_retrieval_rate`: 1.0
- `unsupported_vector_score_question_count`: 0
- `unsupported_low_confidence_retrieval_rate`: None
- `unsupported_average_top_retrieval_score`: 1.0
- `unsupported_average_top_adjusted_score`: 0.9861
- `unsupported_average_top_vector_similarity`: None
- `average_retrieval_latency_ms`: 68
- `p50_retrieval_latency_ms`: 56
- `p95_retrieval_latency_ms`: 117
- `average_qdrant_search_ms`: None
- `average_lexical_ms`: 62
- `average_hybrid_total_ms`: None
- `expected_source_hit_at_1`: 0.7333
- `expected_source_hit_at_3`: 0.9
- `expected_source_hit_at_5`: 0.9
- `mrr`: 0.8

## Metric denominators

- Hit@K is the fraction of supported questions whose expected source appears in the first K results.
- MRR is the mean reciprocal rank of the first expected source over supported questions only.
- Unsupported questions never enter source Hit@K or MRR; their retrieval signals are diagnostics only.
- Normalized lexical and RRF scores are ranking values, not calibrated confidence probabilities.

## Quality gates

- All configured gates passed.

## Per-question evidence

- `phishing_clicked_link_001` behavior=`answer` expected_rank=`1` latency_ms=`233`
- `phishing_report_email_002` behavior=`answer` expected_rank=`1` latency_ms=`116`
- `phishing_credentials_003` behavior=`answer` expected_rank=`1` latency_ms=`117`
- `lost_laptop_001` behavior=`answer` expected_rank=`1` latency_ms=`117`
- `stolen_laptop_002` behavior=`answer` expected_rank=`1` latency_ms=`125`
- `lost_customer_data_003` behavior=`answer` expected_rank=`1` latency_ms=`101`
- `lost_mfa_phone_001` behavior=`answer` expected_rank=`3` latency_ms=`63`
- `mfa_reset_002` behavior=`answer` expected_rank=`1` latency_ms=`56`
- `mfa_suspicious_prompt_003` behavior=`answer` expected_rank=`2` latency_ms=`55`
- `software_figma_001` behavior=`answer` expected_rank=`1` latency_ms=`54`
- `software_nonstandard_002` behavior=`answer` expected_rank=`1` latency_ms=`54`
- `software_license_003` behavior=`answer` expected_rank=`1` latency_ms=`59`
- `access_prod_admin_001` behavior=`answer` expected_rank=`1` latency_ms=`58`
- `access_repo_002` behavior=`answer` expected_rank=`1` latency_ms=`56`
- `access_remove_003` behavior=`answer` expected_rank=`1` latency_ms=`56`
- `priority_p1_001` behavior=`answer` expected_rank=`1` latency_ms=`55`
- `priority_response_time_002` behavior=`answer` expected_rank=`1` latency_ms=`56`
- `service_catalog_003` behavior=`answer` expected_rank=`3` latency_ms=`57`
- `data_confidential_001` behavior=`answer` expected_rank=`1` latency_ms=`56`
- `data_share_external_002` behavior=`answer` expected_rank=`2` latency_ms=`55`
- `data_leak_003` behavior=`answer` expected_rank=`None` latency_ms=`56`
- `onboarding_001` behavior=`answer` expected_rank=`None` latency_ms=`56`
- `onboarding_accounts_002` behavior=`answer` expected_rank=`1` latency_ms=`56`
- `remote_access_vpn_001` behavior=`answer` expected_rank=`1` latency_ms=`56`
- `ransomware_001` behavior=`answer` expected_rank=`3` latency_ms=`56`
- `incident_response_001` behavior=`answer` expected_rank=`1` latency_ms=`57`
- `password_auth_001` behavior=`answer` expected_rank=`1` latency_ms=`56`
- `access_policy_004` behavior=`answer` expected_rank=`None` latency_ms=`56`
- `software_security_review_004` behavior=`answer` expected_rank=`1` latency_ms=`57`
- `hardware_laptop_001` behavior=`answer` expected_rank=`1` latency_ms=`55`
- `unsupported_car_policy_001` behavior=`refuse` expected_rank=`None` latency_ms=`57`
- `unsupported_travel_002` behavior=`refuse` expected_rank=`None` latency_ms=`54`
- `unsupported_cafeteria_003` behavior=`refuse` expected_rank=`None` latency_ms=`55`
- `unsupported_dog_004` behavior=`refuse` expected_rank=`None` latency_ms=`55`
- `unsupported_sales_commission_005` behavior=`refuse` expected_rank=`None` latency_ms=`56`
- `unsupported_parking_006` behavior=`refuse` expected_rank=`None` latency_ms=`55`
- `unsupported_holiday_007` behavior=`refuse` expected_rank=`None` latency_ms=`56`
- `unsupported_payroll_008` behavior=`refuse` expected_rank=`None` latency_ms=`56`
- `unsupported_building_hours_009` behavior=`refuse` expected_rank=`None` latency_ms=`58`
- `unsupported_procurement_010` behavior=`refuse` expected_rank=`None` latency_ms=`63`
