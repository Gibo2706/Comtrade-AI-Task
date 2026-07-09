# Retrieval Evaluation Report

- Retrieval mode: `hybrid`
- Total questions: `40`

## Metrics

- `total_questions`: 40
- `expected_source_hit_at_1`: 0.9
- `expected_source_hit_at_3`: 0.925
- `expected_source_hit_at_5`: 0.975
- `mrr`: 0.9232
- `internal_preference_rate`: 0.7143
- `no_answer_retrieval_low_score_rate`: 0.0
- `average_retrieval_latency_ms`: 209
- `average_qdrant_search_ms`: 6
- `average_lexical_ms`: 121
- `average_hybrid_total_ms`: 209

## No-Answer Caveat

- Retrieval-only metrics validate source ranking, but they cannot prove no-answer behavior, LLM bypass, or citation leakage. Use `--mode answer` for unsupported-question refusal checks.

## Quality Gates

- All configured gates passed.

## Questions

- `phishing_clicked_link_001` What should I do if I clicked a phishing link?
- `phishing_report_email_002` How do I report a suspicious phishing email?
- `phishing_credentials_003` I entered my password on a suspicious site. What now?
- `lost_laptop_001` I lost my laptop. What should I do?
- `stolen_laptop_002` My laptop was stolen from my car. Who do I contact?
- `lost_customer_data_003` What if my lost laptop had customer data on it?
- `lost_mfa_phone_001` I lost my MFA phone. How do I regain access?
- `mfa_reset_002` How do I request an MFA reset?
- `mfa_suspicious_prompt_003` What should I do if I get a suspicious MFA approval prompt?
- `software_figma_001` How do I request Figma?
- `software_nonstandard_002` What is the process for non-standard software approval?
- `software_license_003` Who approves a new paid software license?
- `access_prod_admin_001` Who approves production admin access?
- `access_repo_002` How do I request repository access?
- `access_remove_003` What should happen when someone no longer needs access?
- `priority_p1_001` What are P1 and P2 incidents?
- `priority_response_time_002` What is the expected response time for urgent IT incidents?
- `service_catalog_003` What services does the IT Service Desk support?
- `data_confidential_001` What is confidential data?
- `data_share_external_002` Can I share confidential data externally?
- `data_leak_003` What should I do if I accidentally shared sensitive data?
- `onboarding_001` How do I get onboarded?
- `onboarding_accounts_002` What IT accounts are needed during onboarding?
- `remote_access_vpn_001` What guidance exists for VPN or remote access security?
- `ransomware_001` What should the organization do for ransomware preparation?
- `incident_response_001` What are the main incident response functions?
- `password_auth_001` What does NIST say about authenticator management?
- `access_policy_004` What is user access management supposed to control?
- `software_security_review_004` Does new software need a security review?
- `hardware_laptop_001` How do I request a replacement laptop?
- `unsupported_car_policy_001` What is the company car policy?
- `unsupported_travel_002` What is the travel reimbursement policy?
- `unsupported_cafeteria_003` What is the cafeteria menu?
- `unsupported_dog_004` Can I bring my dog to the office?
- `unsupported_sales_commission_005` What is the sales commission plan?
- `unsupported_parking_006` What is the office parking policy?
- `unsupported_holiday_007` How many vacation days do employees get?
- `unsupported_payroll_008` When is payroll processed this month?
- `unsupported_building_hours_009` What are the building opening hours on Saturday?
- `unsupported_procurement_010` What is the procurement threshold for office furniture?
