# Ingestion Report

## Summary

| Metric | Value |
|---|---:|
| Documents expected | 14 |
| Documents processed | 14 |
| Documents failed | 0 |
| Pages processed | 333 |
| Chunks created | 279 |
| Average chunk length | 3229.75 chars |
| Minimum chunk length | 587 chars |
| Maximum chunk length | 3588 chars |
| Chunks missing section | 0 |
| Chunks missing required metadata | 0 |

## Document Stats

| Document | Pages | Empty pages | Chunks |
|---|---:|---:|---:|
| `int_internal_access_request_process` | 6 | 0 | 4 |
| `int_internal_it_service_catalog` | 7 | 0 | 4 |
| `int_internal_security_escalation_matrix` | 6 | 0 | 4 |
| `int_internal_software_request_process` | 6 | 0 | 4 |
| `pub_boku_it_onboarding_checklist` | 9 | 0 | 4 |
| `pub_cisa_phishing_guidance` | 14 | 0 | 10 |
| `pub_cisa_stopransomware_guide` | 31 | 0 | 25 |
| `pub_eu_oots_service_desk_sla` | 9 | 0 | 4 |
| `pub_lshtm_data_classification_policy` | 5 | 0 | 3 |
| `pub_new_hampshire_non_standard_software_request_procedure` | 4 | 0 | 2 |
| `pub_nist_sp_800_46r2` | 53 | 0 | 73 |
| `pub_nist_sp_800_61r3` | 48 | 0 | 37 |
| `pub_nist_sp_800_63b4` | 129 | 0 | 101 |
| `pub_trinity_user_access_management_policy` | 6 | 0 | 4 |

## Warnings

- No warnings.

## Failed Documents

- No failed documents.

## Quality Observations

- The pipeline created 279 page-aware chunks from 14 documents.
- 0 chunks use the fallback section label.
- 0 chunks are missing required metadata.
- Pages with no extractable text are listed in the JSON report by document.

## Release Check

Review `sample_chunks.md` after any ingestion change. Fail release verification if a document fails, required metadata is missing, or citation page ranges are invalid; then rebuild the downstream indexes intentionally.
