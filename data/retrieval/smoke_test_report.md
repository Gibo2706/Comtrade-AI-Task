# Retrieval Smoke Test Report

- total_tests: `7`
- expected_source_in_top_1_count: `6`
- expected_source_in_top_3_count: `7`
- expected_source_in_top_1_rate: `0.8571`
- expected_source_in_top_3_rate: `1.0`
- failed_tests: `0`
- top_k: `8`
- candidate_k: `30`
- started_at: `2026-07-08T08:32:01Z`
- finished_at: `2026-07-08T08:32:06Z`

## Tests

### phishing_clicked_link - PASS

- query: What should I do if I clicked a phishing link?
- query_type: `security_incident`
- expected_strong_sources: `int_internal_security_escalation_matrix`
- expected_source_rank: `1`
- expected_source_in_top_1: `True`
- expected_source_in_top_3: `True`
- top_result: `int_internal_security_escalation_matrix` / `int_internal_security_escalation_matrix__p005__chunk001` adjusted=0.576359

Top results:

- 1. `int_internal_security_escalation_matrix` | `Internal Security Escalation Matrix` | vector=0.4414 | adjusted=0.576359
- 2. `int_internal_security_escalation_matrix` | `Internal Security Escalation Matrix` | vector=0.4053 | adjusted=0.540329
- 3. `int_internal_security_escalation_matrix` | `Internal Security Escalation Matrix` | vector=0.3948 | adjusted=0.52976
- 4. `pub_cisa_phishing_guidance` | `CISA Phishing Guidance - Stopping the Attack Cycle at Phase One` | vector=0.4708 | adjusted=0.510824
- 5. `pub_cisa_phishing_guidance` | `CISA Phishing Guidance - Stopping the Attack Cycle at Phase One` | vector=0.4530 | adjusted=0.493032
- 6. `pub_cisa_phishing_guidance` | `CISA Phishing Guidance - Stopping the Attack Cycle at Phase One` | vector=0.4364 | adjusted=0.476358
- 7. `pub_cisa_phishing_guidance` | `CISA Phishing Guidance - Stopping the Attack Cycle at Phase One` | vector=0.4337 | adjusted=0.473729
- 8. `pub_cisa_phishing_guidance` | `CISA Phishing Guidance - Stopping the Attack Cycle at Phase One` | vector=0.4314 | adjusted=0.471415

### non_standard_software_request - PASS

- query: How do I request non-standard software?
- query_type: `software_request`
- expected_strong_sources: `int_internal_software_request_process`
- expected_source_rank: `1`
- expected_source_in_top_1: `True`
- expected_source_in_top_3: `True`
- top_result: `int_internal_software_request_process` / `int_internal_software_request_process__p001__chunk001` adjusted=0.728549

Top results:

- 1. `int_internal_software_request_process` | `Internal Software Request Process` | vector=0.5935 | adjusted=0.728549
- 2. `int_internal_software_request_process` | `Internal Software Request Process` | vector=0.5627 | adjusted=0.697685
- 3. `int_internal_software_request_process` | `Internal Software Request Process` | vector=0.4975 | adjusted=0.632462
- 4. `pub_new_hampshire_non_standard_software_request_procedure` | `State of New Hampshire - Non-Standard Software Request SOP` | vector=0.5945 | adjusted=0.604498
- 5. `pub_new_hampshire_non_standard_software_request_procedure` | `State of New Hampshire - Non-Standard Software Request SOP` | vector=0.4631 | adjusted=0.47311
- 6. `int_internal_it_service_catalog` | `Internal IT Service Catalog` | vector=0.4137 | adjusted=0.413694
- 7. `int_internal_it_service_catalog` | `Internal IT Service Catalog` | vector=0.4040 | adjusted=0.403958
- 8. `int_internal_software_request_process` | `Internal Software Request Process` | vector=0.3504 | adjusted=0.380437

### admin_access_approval - PASS

- query: Who approves admin access to production systems?
- query_type: `access_request`
- expected_strong_sources: `int_internal_access_request_process`
- expected_source_rank: `1`
- expected_source_in_top_1: `True`
- expected_source_in_top_3: `True`
- top_result: `int_internal_access_request_process` / `int_internal_access_request_process__p002__chunk001` adjusted=0.758534

Top results:

- 1. `int_internal_access_request_process` | `Internal Access Request Process` | vector=0.6235 | adjusted=0.758534
- 2. `int_internal_access_request_process` | `Internal Access Request Process` | vector=0.5856 | adjusted=0.720638
- 3. `int_internal_access_request_process` | `Internal Access Request Process` | vector=0.5169 | adjusted=0.651911
- 4. `int_internal_access_request_process` | `Internal Access Request Process` | vector=0.5063 | adjusted=0.641317
- 5. `pub_trinity_user_access_management_policy` | `Trinity University User Access Management Policy` | vector=0.5138 | adjusted=0.523761
- 6. `pub_nist_sp_800_61r3` | `NIST SP 800-61 Rev. 3 - Incident Response Recommendations and Considerations for Cybersecurity Risk Management` | vector=0.4415 | adjusted=0.451494
- 7. `int_internal_software_request_process` | `Internal Software Request Process` | vector=0.4396 | adjusted=0.439618
- 8. `pub_trinity_user_access_management_policy` | `Trinity University User Access Management Policy` | vector=0.4274 | adjusted=0.437424

### p1_p2_incidents - PASS

- query: What are P1 and P2 incidents?
- query_type: `service_desk_sla`
- expected_strong_sources: `int_internal_it_service_catalog`
- expected_source_rank: `2`
- expected_source_in_top_1: `False`
- expected_source_in_top_3: `True`
- top_result: `pub_eu_oots_service_desk_sla` / `pub_eu_oots_service_desk_sla__p006__chunk001` adjusted=0.512567

Top results:

- 1. `pub_eu_oots_service_desk_sla` | `European Commission OOTS Service Desk SLA` | vector=0.4726 | adjusted=0.512567
- 2. `int_internal_it_service_catalog` | `Internal IT Service Catalog` | vector=0.3715 | adjusted=0.506481
- 3. `int_internal_security_escalation_matrix` | `Internal Security Escalation Matrix` | vector=0.3863 | adjusted=0.466281
- 4. `pub_eu_oots_service_desk_sla` | `European Commission OOTS Service Desk SLA` | vector=0.4206 | adjusted=0.460551
- 5. `pub_nist_sp_800_61r3` | `NIST SP 800-61 Rev. 3 - Incident Response Recommendations and Considerations for Cybersecurity Risk Management` | vector=0.4284 | adjusted=0.428353
- 6. `pub_nist_sp_800_61r3` | `NIST SP 800-61 Rev. 3 - Incident Response Recommendations and Considerations for Cybersecurity Risk Management` | vector=0.4262 | adjusted=0.426216
- 7. `pub_nist_sp_800_61r3` | `NIST SP 800-61 Rev. 3 - Incident Response Recommendations and Considerations for Cybersecurity Risk Management` | vector=0.4226 | adjusted=0.422559
- 8. `pub_nist_sp_800_61r3` | `NIST SP 800-61 Rev. 3 - Incident Response Recommendations and Considerations for Cybersecurity Risk Management` | vector=0.4178 | adjusted=0.417789

### stolen_laptop - PASS

- query: What should I do if my laptop is stolen?
- query_type: `internal_procedure`
- expected_strong_sources: `int_internal_security_escalation_matrix`
- expected_source_rank: `1`
- expected_source_in_top_1: `True`
- expected_source_in_top_3: `True`
- top_result: `int_internal_security_escalation_matrix` / `int_internal_security_escalation_matrix__p002__chunk001` adjusted=0.535746

Top results:

- 1. `int_internal_security_escalation_matrix` | `Internal Security Escalation Matrix` | vector=0.4557 | adjusted=0.535746
- 2. `pub_cisa_stopransomware_guide` | `CISA StopRansomware Guide` | vector=0.3434 | adjusted=0.353372
- 3. `pub_cisa_stopransomware_guide` | `CISA StopRansomware Guide` | vector=0.3347 | adjusted=0.34466
- 4. `pub_nist_sp_800_46r2` | `NIST SP 800-46 Rev. 2 - Guide to Enterprise Telework, Remote Access, and Bring Your Own Device Security` | vector=0.3401 | adjusted=0.340087
- 5. `pub_cisa_stopransomware_guide` | `CISA StopRansomware Guide` | vector=0.3274 | adjusted=0.337388
- 6. `pub_nist_sp_800_46r2` | `NIST SP 800-46 Rev. 2 - Guide to Enterprise Telework, Remote Access, and Bring Your Own Device Security` | vector=0.3320 | adjusted=0.331983
- 7. `pub_cisa_stopransomware_guide` | `CISA StopRansomware Guide` | vector=0.3206 | adjusted=0.330648
- 8. `pub_cisa_stopransomware_guide` | `CISA StopRansomware Guide` | vector=0.3185 | adjusted=0.328531

### confidential_data_classification - PASS

- query: How is confidential data classified?
- query_type: `general_reference`
- expected_strong_sources: `pub_lshtm_data_classification_policy`
- expected_source_rank: `1`
- expected_source_in_top_1: `True`
- expected_source_in_top_3: `True`
- top_result: `pub_lshtm_data_classification_policy` / `pub_lshtm_data_classification_policy__p002__chunk001` adjusted=0.720882

Top results:

- 1. `pub_lshtm_data_classification_policy` | `LSHTM Data Classification and Handling Policy` | vector=0.6909 | adjusted=0.720882
- 2. `pub_lshtm_data_classification_policy` | `LSHTM Data Classification and Handling Policy` | vector=0.6275 | adjusted=0.657479
- 3. `pub_lshtm_data_classification_policy` | `LSHTM Data Classification and Handling Policy` | vector=0.5604 | adjusted=0.59036
- 4. `pub_nist_sp_800_46r2` | `NIST SP 800-46 Rev. 2 - Guide to Enterprise Telework, Remote Access, and Bring Your Own Device Security` | vector=0.4725 | adjusted=0.48249
- 5. `pub_nist_sp_800_46r2` | `NIST SP 800-46 Rev. 2 - Guide to Enterprise Telework, Remote Access, and Bring Your Own Device Security` | vector=0.4239 | adjusted=0.433879
- 6. `pub_nist_sp_800_46r2` | `NIST SP 800-46 Rev. 2 - Guide to Enterprise Telework, Remote Access, and Bring Your Own Device Security` | vector=0.4115 | adjusted=0.421482
- 7. `pub_nist_sp_800_61r3` | `NIST SP 800-61 Rev. 3 - Incident Response Recommendations and Considerations for Cybersecurity Risk Management` | vector=0.3945 | adjusted=0.40451
- 8. `pub_nist_sp_800_46r2` | `NIST SP 800-46 Rev. 2 - Guide to Enterprise Telework, Remote Access, and Bring Your Own Device Security` | vector=0.3943 | adjusted=0.40427

### lost_mfa_device - PASS

- query: What should I do if I lost my MFA device?
- query_type: `security_incident`
- expected_strong_sources: `int_internal_it_service_catalog, int_internal_security_escalation_matrix`
- expected_source_rank: `1`
- expected_source_in_top_1: `True`
- expected_source_in_top_3: `True`
- top_result: `int_internal_security_escalation_matrix` / `int_internal_security_escalation_matrix__p002__chunk001` adjusted=0.578706

Top results:

- 1. `int_internal_security_escalation_matrix` | `Internal Security Escalation Matrix` | vector=0.4437 | adjusted=0.578706
- 2. `int_internal_security_escalation_matrix` | `Internal Security Escalation Matrix` | vector=0.3777 | adjusted=0.512726
- 3. `pub_nist_sp_800_63b4` | `NIST SP 800-63B-4 - Digital Identity Guidelines: Authentication and Authenticator Management` | vector=0.3391 | adjusted=0.37914
- 4. `pub_cisa_phishing_guidance` | `CISA Phishing Guidance - Stopping the Attack Cycle at Phase One` | vector=0.3518 | adjusted=0.361827
- 5. `pub_nist_sp_800_63b4` | `NIST SP 800-63B-4 - Digital Identity Guidelines: Authentication and Authenticator Management` | vector=0.3147 | adjusted=0.354742
- 6. `int_internal_it_service_catalog` | `Internal IT Service Catalog` | vector=0.3171 | adjusted=0.347095
- 7. `pub_nist_sp_800_63b4` | `NIST SP 800-63B-4 - Digital Identity Guidelines: Authentication and Authenticator Management` | vector=0.3032 | adjusted=0.34317
- 8. `pub_nist_sp_800_63b4` | `NIST SP 800-63B-4 - Digital Identity Guidelines: Authentication and Authenticator Management` | vector=0.2964 | adjusted=0.336371
