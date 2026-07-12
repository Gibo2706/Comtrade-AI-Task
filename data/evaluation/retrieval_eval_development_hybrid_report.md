# Retrieval Evaluation Report

- Evaluated at: `2026-07-12T20:39:33Z`
- Dataset split: `development`
- Dataset path: `data/evaluation/questions_development.jsonl`
- Dataset SHA-256: `d073cc9867c255f14a9bd10c416e2f037949b50742c22586f46c02e7719b49e0`
- Dataset total questions: `40`
- Evaluated questions: `40`
- Retrieval mode: `hybrid`
- Total questions: `40`
- Supported denominator: `30`
- Unsupported diagnostic count: `10`

## Metrics

- `total_questions`: 40
- `supported_question_count`: 30
- `unsupported_question_count`: 10
- `supported_hit_at_1`: 0.8667
- `supported_hit_at_3`: 0.9
- `supported_hit_at_5`: 0.9667
- `supported_mrr`: 0.8975
- `supported_expected_source_match_rate`: 1.0
- `page_labeled_supported_question_count`: 0
- `supported_expected_page_match_rate`: None
- `internal_preference_rate`: 0.9048
- `unsupported_nonempty_retrieval_rate`: 1.0
- `unsupported_vector_score_question_count`: 10
- `unsupported_low_confidence_retrieval_rate`: 1.0
- `unsupported_average_top_retrieval_score`: 1.0
- `unsupported_average_top_adjusted_score`: 0.9901
- `unsupported_average_top_vector_similarity`: 0.2933
- `average_retrieval_latency_ms`: 180
- `p50_retrieval_latency_ms`: 138
- `p95_retrieval_latency_ms`: 203
- `average_qdrant_search_ms`: 7
- `average_lexical_ms`: 74
- `average_hybrid_total_ms`: 179
- `expected_source_hit_at_1`: 0.8667
- `expected_source_hit_at_3`: 0.9
- `expected_source_hit_at_5`: 0.9667
- `mrr`: 0.8975

## Metric denominators

- Hit@K is the fraction of supported questions whose expected source appears in the first K results.
- MRR is the mean reciprocal rank of the first expected source over supported questions only.
- Unsupported questions never enter source Hit@K or MRR; their retrieval signals are diagnostics only.
- Normalized lexical and RRF scores are ranking values, not calibrated confidence probabilities.

## Quality gates

- All configured gates passed.

## Per-question evidence

- `phishing_clicked_link_001` behavior=`answer` expected_rank=`1` latency_ms=`1510`
- `phishing_report_email_002` behavior=`answer` expected_rank=`1` latency_ms=`124`
- `phishing_credentials_003` behavior=`answer` expected_rank=`1` latency_ms=`135`
- `lost_laptop_001` behavior=`answer` expected_rank=`1` latency_ms=`166`
- `stolen_laptop_002` behavior=`answer` expected_rank=`1` latency_ms=`150`
- `lost_customer_data_003` behavior=`answer` expected_rank=`1` latency_ms=`140`
- `lost_mfa_phone_001` behavior=`answer` expected_rank=`3` latency_ms=`170`
- `mfa_reset_002` behavior=`answer` expected_rank=`1` latency_ms=`175`
- `mfa_suspicious_prompt_003` behavior=`answer` expected_rank=`1` latency_ms=`133`
- `software_figma_001` behavior=`answer` expected_rank=`1` latency_ms=`129`
- `software_nonstandard_002` behavior=`answer` expected_rank=`1` latency_ms=`152`
- `software_license_003` behavior=`answer` expected_rank=`1` latency_ms=`203`
- `access_prod_admin_001` behavior=`answer` expected_rank=`1` latency_ms=`173`
- `access_repo_002` behavior=`answer` expected_rank=`1` latency_ms=`131`
- `access_remove_003` behavior=`answer` expected_rank=`1` latency_ms=`121`
- `priority_p1_001` behavior=`answer` expected_rank=`5` latency_ms=`133`
- `priority_response_time_002` behavior=`answer` expected_rank=`1` latency_ms=`140`
- `service_catalog_003` behavior=`answer` expected_rank=`1` latency_ms=`207`
- `data_confidential_001` behavior=`answer` expected_rank=`1` latency_ms=`136`
- `data_share_external_002` behavior=`answer` expected_rank=`1` latency_ms=`169`
- `data_leak_003` behavior=`answer` expected_rank=`1` latency_ms=`187`
- `onboarding_001` behavior=`answer` expected_rank=`7` latency_ms=`159`
- `onboarding_accounts_002` behavior=`answer` expected_rank=`1` latency_ms=`136`
- `remote_access_vpn_001` behavior=`answer` expected_rank=`1` latency_ms=`131`
- `ransomware_001` behavior=`answer` expected_rank=`1` latency_ms=`128`
- `incident_response_001` behavior=`answer` expected_rank=`1` latency_ms=`135`
- `password_auth_001` behavior=`answer` expected_rank=`1` latency_ms=`135`
- `access_policy_004` behavior=`answer` expected_rank=`4` latency_ms=`142`
- `software_security_review_004` behavior=`answer` expected_rank=`1` latency_ms=`145`
- `hardware_laptop_001` behavior=`answer` expected_rank=`1` latency_ms=`137`
- `unsupported_car_policy_001` behavior=`refuse` expected_rank=`None` latency_ms=`121`
- `unsupported_travel_002` behavior=`refuse` expected_rank=`None` latency_ms=`122`
- `unsupported_cafeteria_003` behavior=`refuse` expected_rank=`None` latency_ms=`148`
- `unsupported_dog_004` behavior=`refuse` expected_rank=`None` latency_ms=`138`
- `unsupported_sales_commission_005` behavior=`refuse` expected_rank=`None` latency_ms=`151`
- `unsupported_parking_006` behavior=`refuse` expected_rank=`None` latency_ms=`143`
- `unsupported_holiday_007` behavior=`refuse` expected_rank=`None` latency_ms=`127`
- `unsupported_payroll_008` behavior=`refuse` expected_rank=`None` latency_ms=`134`
- `unsupported_building_hours_009` behavior=`refuse` expected_rank=`None` latency_ms=`130`
- `unsupported_procurement_010` behavior=`refuse` expected_rank=`None` latency_ms=`158`
