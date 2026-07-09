# Internal Access Request Process

| Field | Value |
|---|---|
| Company | Comtrade Demo Enterprise |
| Document ID | CDE-IAM-ACC-001 |
| Version | 1.0 |
| Effective date | 2026-05-01 |
| Owner | Identity and Access Management |
| Audience | Employees, managers, data owners, system owners, service desk agents, security reviewers |
| Confidentiality | Internal |
| Review cycle | Semiannual |

## 1. Purpose

This document describes how employees request access to systems, repositories, environments, data stores, shared resources, and privileged roles at Comtrade Demo Enterprise. The process supports least privilege, approval traceability, segregation of duties, and timely removal of access.

Access must be requested through the official workflow. Direct messages, informal approvals, and copied permissions from another employee are not sufficient evidence of authorization.

## 2. Core Principles

### Least Privilege

Users receive only the access needed to perform approved work, for the minimum practical duration. Broad access such as administrator, production write, domain admin, billing owner, repository owner, or database owner requires stronger justification and security review.

### Business Justification

Every request must explain why access is needed, what work will be performed, what system or data is involved, and how long access is required. "Same as colleague" is not an acceptable justification by itself.

### Approval Accountability

Managers approve business need. Data owners approve access to data. System owners approve application roles. Security approves privileged, production, emergency, or high-risk access.

---

## 3. Access Types

| Access type | Examples | Required approvals |
|---|---|---|
| Standard business application access | CRM user, HR self-service, finance viewer | Manager and system owner if required |
| Repository access | Git repository read, write, maintainer | Manager and repository owner |
| Environment access | Development, test, staging, production | Manager and environment owner; Security for production write |
| Data access | Customer data, employee data, finance data, confidential reports | Manager and data owner |
| Privileged access | Admin role, break-glass, production deploy, database admin | Manager, owner, and Security |
| Temporary access | Time-bound access for project, audit, incident, or coverage | Manager and owner, expiry date required |
| Emergency access | Immediate access needed to restore service or handle incident | Manager or incident commander plus Security after-the-fact review |

## 4. Required Request Fields

| Field | Required | Description |
|---|---|---|
| Requester | Yes | Person who will receive access |
| Employment type | Yes | Employee, contractor, intern, vendor, or service account owner |
| Manager | Yes | Accountable manager |
| System or repository | Yes | Exact application, repository, database, folder, or environment |
| Role requested | Yes | Named role, group, permission set, or privilege |
| Business justification | Yes | Work outcome and reason access is required |
| Data classification | Yes | Highest classification accessible through the role |
| Duration | Yes | Permanent with review, temporary until date, or emergency duration |
| Production impact | Yes | Whether access can affect production services or data |
| Segregation of duties concern | Yes | Conflicting roles or approval authority |
| Data owner | If data access | Owner of the data domain |
| System owner | If application or environment access | Owner of the system or platform |

Requests missing role name, target system, business justification, or duration are returned to the requester.

---

## 5. Request Workflow

1. **Draft** - The requester prepares the form and identifies the target role.
2. **Submitted** - The service desk or IAM queue checks completeness.
3. **Manager approval** - The manager confirms the business need and employment status.
4. **Owner approval** - Data owner, system owner, repository owner, or environment owner approves the role.
5. **Security review** - Required for privileged, production, emergency, broad, external, or high-risk access.
6. **Approval decision** - IAM confirms all required approvals and checks conflicts.
7. **Provisioning** - IAM or the system owner grants access using approved groups or roles.
8. **Validation** - The requester confirms access works and is limited to the approved scope.
9. **Review or expiry** - Temporary access expires automatically or is reviewed before renewal.

## 6. Status Lifecycle

| Status | Meaning | Owner |
|---|---|---|
| draft | Request is being prepared | Requester |
| submitted | Request is ready for intake | Service desk or IAM |
| manager_approved | Manager approved business need | Manager |
| owner_approved | Data, system, repository, or environment owner approved | Owner |
| security_review | Security review is active | Security Operations or IAM Security |
| approved | All required approvals are complete | IAM |
| rejected | Request is denied with reason | Approver or IAM |
| provisioned | Access has been granted | IAM or system owner |
| expired | Temporary access ended or was removed | IAM |

Status values must be used exactly as written for reporting consistency.

---

## 7. Approval Rules

### Manager Approval

The manager confirms that the access supports the employee's role or assigned project. Managers must not approve access for work they do not understand or for systems outside the requester's responsibilities.

### Data Owner Approval

Data owner approval is required when access exposes customer, employee, finance, legal, regulated, confidential, or strategic data. The data owner may limit access to read-only, masked data, a specific region, a defined dataset, or a time-bound project window.

### Security Approval for Privileged Access

Security approval is required for privileged access, production write access, admin roles, security tools, identity systems, logging platforms, backup systems, cloud consoles, and any role that can grant access to others.

Security may require MFA, privileged access management, session recording, just-in-time access, break-glass storage, training, or manager reapproval every 30 to 90 days.

## 8. Temporary, Production, and Admin Access

Temporary access must have an expiry date. Access longer than 90 days should be treated as standing access and included in periodic access review.

Production access requires a business justification tied to operational responsibility, incident response, deployment duty, or approved support role. Write access to production must not be granted for convenience or troubleshooting if a safer read-only role is sufficient.

Admin access is granted only when standard roles cannot meet the business need. Admin roles must be assigned to named users or managed service accounts, never shared accounts, unless an approved break-glass control is in place.

---

## 9. Access Review

Access reviews verify that assigned permissions still match business need. Review frequency depends on risk:

| Access category | Review frequency | Reviewer |
|---|---|---|
| Standard application access | Every 12 months | Manager or system owner |
| Confidential data access | Every 6 months | Data owner |
| Production write access | Every 3 months | System owner and Security |
| Privileged admin access | Every 3 months or less | Security and system owner |
| Emergency access | Within 5 business days after use | Security and incident owner |

Reviewers must remove access that is no longer needed, cannot be justified, belongs to inactive users, or conflicts with segregation of duties.

## 10. Offboarding and Access Removal

HR termination, contract end, role transfer, manager change, and project closure can trigger access removal. Standard employee offboarding removes normal access on the termination date. High-risk departures may require immediate access suspension.

Managers must notify IAM when an employee changes role or no longer needs project access. Temporary access should expire automatically, but owners remain accountable for confirming removal.

## 11. Emergency Access

Emergency access is allowed only when immediate access is needed to restore a critical service, investigate a security incident, meet a legal obligation, or prevent material business harm.

Emergency access must be time-bound, logged, reviewed after use, and removed when the emergency ends. If approval cannot be obtained before provisioning, the incident commander may authorize access and Security must review the case within 5 business days.

## 12. Segregation of Duties

Segregation of duties prevents one person from controlling conflicting steps in a sensitive process. Examples include creating and approving payments, developing and approving production deployment without review, requesting and approving own privileged access, or administering logs for a system they operate without independent oversight.

IAM must flag potential conflicts to the manager, system owner, and Security. Approval may require compensating controls such as monitoring, dual approval, periodic review, or denial of one conflicting role.

---

## 13. Example Access Request Form

| Field | Example response |
|---|---|
| Requester | Marko Jovanovic |
| Department | Platform Engineering |
| Manager | Ivana Nikolic |
| System | Production Kubernetes cluster CDE-PROD-EU1 |
| Role requested | Read-only namespace viewer for billing-service |
| Business justification | Troubleshoot customer billing latency during on-call rotation |
| Data classification | Internal service telemetry, no customer payload data |
| Duration | Temporary, 2026-05-10 to 2026-06-10 |
| Production impact | Read-only, no deploy or edit rights |
| Owner approval | Platform Operations owner |
| Security review needed | Yes, production environment |

## 14. Version History

| Version | Date | Author | Notes |
|---|---|---|---|
| 1.0 | 2026-05-01 | Identity and Access Management | Initial access request process |
