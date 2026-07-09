# Internal Software Request Process

| Field | Value |
|---|---|
| Company | Comtrade Demo Enterprise |
| Document ID | CDE-IT-SW-001 |
| Version | 1.0 |
| Effective date | 2026-04-01 |
| Owner | IT Service Management |
| Audience | Employees, managers, service desk agents, procurement, security reviewers |
| Confidentiality | Internal |
| Review cycle | Semiannual |

## 1. Purpose

This document describes how employees request new, upgraded, or non-standard software at Comtrade Demo Enterprise. The process ensures that software is useful, licensed correctly, secure enough for company use, compatible with managed devices, and appropriate for the data it will process.

Employees should use approved standard software whenever possible. Non-standard software may be approved when there is a clear business need, no approved alternative exists, and the risk is acceptable.

## 2. Standard vs Non-Standard Software

| Type | Definition | Examples | Approval path |
|---|---|---|---|
| Standard software | Software already approved, packaged, licensed, and available in the company catalog | Office productivity tools, approved browsers, approved IDEs, endpoint utilities | Service desk fulfillment |
| Restricted standard software | Approved only for specific roles, regions, cost centers, or environments | Database clients, design tools, privileged admin utilities | Manager approval plus catalog eligibility check |
| Non-standard software | Software not in the approved catalog or not approved for the requester's role | New SaaS tool, unapproved browser extension, open source desktop tool, trial product | Full software request workflow |
| Emergency exception | Temporary approval needed to address urgent business or production issue | Vendor diagnostic tool needed during outage | Emergency exception workflow |

Software must not be installed from personal accounts, personal cloud storage, unverified download sites, or license keys purchased outside company procurement.

---

## 3. Approved Software Catalog

The approved software catalog is maintained by IT Service Management with input from Security, Procurement, Legal, and business owners. The catalog records software name, vendor, approved versions, license model, supported platforms, data classification limits, owner, and renewal date.

| Catalog field | Meaning |
|---|---|
| Software name | Product name used for requests and inventory |
| Approved version | Version or version range tested by IT |
| Deployment method | Company portal, managed package, SaaS provisioning, or manual installation |
| License model | Named user, device, concurrent, open source, free tier, or enterprise agreement |
| Data classification limit | Maximum classification approved for processing |
| Business owner | Person accountable for business use and funding |
| Technical owner | IT team responsible for support |
| Review date | Date when risk, usage, and license position must be reviewed |

Employees can request additions to the catalog through the non-standard software process.

## 4. Required Request Fields

| Field | Required | Description |
|---|---|---|
| Requester and department | Yes | Employee who needs the software |
| Manager | Yes | Approver for business need and budget |
| Software name and vendor | Yes | Include product website and version if known |
| Business justification | Yes | Explain the work outcome the software enables |
| Requested users | Yes | Named users, team, or device count |
| Data processed | Yes | Data classification and data types |
| System integrations | Yes | APIs, SSO, repositories, cloud storage, email, or production systems |
| License or cost estimate | If known | Quote, pricing page, trial terms, or renewal cost |
| Required date | Yes | Business deadline and reason |
| Alternatives considered | Yes for non-standard | Explain why approved tools do not meet the need |
| Vendor security information | If available | Security page, SOC 2 report, ISO certificate, DPA, privacy terms |

Requests missing business justification, data classification, or user count remain in draft or are returned for clarification.

---

## 5. Request Workflow

1. **Draft** - The requester completes the software request form.
2. **Submitted** - The service desk checks completeness and duplicates.
3. **Manager approval** - The manager validates business need, budget, and timing.
4. **License review** - Procurement or IT asset management checks license terms, cost, renewal risk, and existing entitlements.
5. **Security review** - Security evaluates vendor risk, permissions, data exposure, authentication, vulnerability history, and endpoint impact.
6. **Data classification review** - The data owner or Privacy reviewer confirms whether the requested software may process the stated data.
7. **Decision** - IT Service Management approves, rejects, or asks for remediation.
8. **Fulfillment** - Approved software is packaged, assigned, configured, or provisioned.
9. **Catalog update** - Reusable approvals are added to the approved catalog with conditions.

## 6. Status Lifecycle

| Status | Meaning | Owner |
|---|---|---|
| draft | Request is being prepared and is not ready for review | Requester |
| submitted | Request is complete enough for intake | Service desk |
| manager_approved | Manager approved business need and budget | Manager |
| security_review | Security review is in progress | Security Operations or GRC |
| approved | Request is approved for fulfillment | IT Service Management |
| rejected | Request is denied with reason | IT Service Management |
| fulfilled | Software was delivered or access was provisioned | Endpoint, SaaS, or Service Desk |

Status names must be used consistently in tickets and reports so the future knowledge assistant can answer lifecycle questions precisely.

---

## 7. Review Criteria

### Manager Approval

The manager confirms the business purpose, funding source, requested users, and priority. Manager approval does not replace security, license, or data review.

### Security Review

Security review considers authentication, MFA support, SSO integration, vendor reputation, vulnerability history, permission model, encryption, logging, export controls, data residency, browser extension risk, endpoint agent behavior, and whether the software requires admin privileges.

Security may approve with conditions such as SSO required, no confidential data, restricted user group, endpoint monitoring, annual review, or use only in a sandbox environment.

### License Review

License review checks whether the company already owns suitable licenses, whether terms allow commercial use, whether free tiers are permitted, whether auto-renewal exists, and whether open source licenses create obligations for distribution, attribution, or source disclosure.

### Data Classification Review

If the software stores, processes, transmits, or analyzes company data, the requester must identify the highest data classification. Confidential, regulated, customer, employee, production, or source code data may require additional controls and data owner approval.

## 8. Expected Turnaround Times

| Request type | Typical target | Notes |
|---|---|---|
| Standard catalog install | 2 business days | Starts after eligibility is confirmed |
| Restricted standard software | 3 to 5 business days | Depends on manager approval |
| Low-risk non-standard desktop tool | 5 to 10 business days | Requires license and security review |
| SaaS tool processing internal data | 10 to 20 business days | Depends on vendor documentation |
| SaaS tool processing confidential or customer data | 20 to 30 business days | May require legal and privacy review |
| Emergency exception | Same day to 2 business days | Temporary and time-bound |

Turnaround targets pause while waiting for requester, manager, vendor, legal, procurement, or data owner information.

## 9. Rejection Reasons

A request may be rejected when:

- An approved alternative already meets the business need.
- The vendor cannot meet security or privacy requirements.
- License terms prohibit business use or create unacceptable obligations.
- The software requires local admin access without sufficient justification.
- The software stores confidential data without approved controls.
- Cost is not approved or budget owner is unclear.
- The tool duplicates an enterprise platform without a documented exception.
- The requester cannot identify a business owner.

Rejections must include a clear reason and, where possible, an approved alternative.

---

## 10. Emergency Exception Process

Emergency exceptions are for urgent production, customer, audit, legal, or security needs where waiting for the normal workflow would cause material harm. The requester must call the service desk, open an emergency software request, and identify the approving manager.

Emergency approval requires Security Operations and IT Service Management approval. Exceptions are temporary, normally limited to 14 calendar days. Before expiry, the requester must either remove the software or complete the normal workflow.

Emergency exceptions are not allowed for convenience, personal preference, unplanned procurement, or avoiding known review concerns.

## 11. Example Request Form

| Field | Example response |
|---|---|
| Software name | Example Analytics Studio |
| Vendor | Example Analytics Ltd. |
| Requester | Ana Petrovic, Finance Operations |
| Users | 8 finance analysts |
| Business justification | Needed to reconcile monthly revenue variance across ERP exports |
| Data classification | Internal and Confidential finance data |
| Integrations | CSV import from ERP export, no direct production connection |
| Alternatives considered | Approved spreadsheet tools cannot handle the required data volume |
| Required date | 2026-05-15 for Q2 close readiness |
| Estimated cost | EUR 420 per user per year |
| Vendor documents | SOC 2 Type II report and DPA available under NDA |

## 12. Version History

| Version | Date | Author | Notes |
|---|---|---|---|
| 1.0 | 2026-04-01 | IT Service Management | Initial software request process |
