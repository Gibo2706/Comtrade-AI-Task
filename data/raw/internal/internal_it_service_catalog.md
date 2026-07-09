# Internal IT Service Catalog

| Field | Value |
|---|---|
| Company | Comtrade Demo Enterprise |
| Document ID | CDE-IT-SVC-001 |
| Version | 1.1 |
| Effective date | 2026-02-01 |
| Owner | IT Service Management |
| Audience | All employees, contractors, managers, service desk agents |
| Confidentiality | Internal |
| Review cycle | Semiannual |

## 1. Purpose

This catalog describes the IT services available to employees of Comtrade Demo Enterprise. It defines how to contact the service desk, which request categories are supported, how incidents are prioritized, what information employees must provide, and when an issue is escalated.

The catalog is intended to make everyday IT support predictable. Employees should be able to identify the right request category, understand realistic response expectations, and provide enough detail for the service desk to act without repeated follow-up.

## 2. Service Desk Contact Channels

The service desk is the single entry point for standard IT help, incidents, access support, endpoint support, software questions, and employee onboarding technology support.

| Channel | Use for | Availability | Notes |
|---|---|---|---|
| Service portal | Standard requests, incidents, software, hardware, access support | 24x7 intake | Preferred channel for all non-urgent requests |
| Email | Follow-up on existing tickets, simple questions | 24x7 intake | Include the ticket number in the subject when replying |
| Phone | P1 and urgent P2 incidents | Business hours, emergency routing after hours | Use when work is blocked for many users or a critical system is down |
| Walk-up desk | Laptop pickup, peripheral replacement, planned appointments | Local office hours | Appointments are recommended |
| Chat | Quick status checks and simple how-to questions | Business hours | Do not send passwords or confidential data in chat |

### Working Hours

Standard service desk working hours are Monday to Friday, 08:00 to 18:00 local office time, excluding local public holidays. The phone line has emergency routing for validated P1 incidents outside business hours.

Requests submitted outside working hours are recorded immediately, but response targets begin at the next business hour unless the ticket is classified as P1.

---

## 3. Request Categories

Employees must choose the closest request category when opening a ticket. If the category is unclear, select "General IT Support" and describe the business impact.

| Category | Examples | Primary owner | Standard fulfillment target |
|---|---|---|---|
| Laptop support | Slow device, damaged keyboard, docking issue, operating system problem | Endpoint Support | 1 to 3 business days after triage |
| Account support | Password reset, locked account, display name correction, mailbox problem | Identity and Collaboration | Same business day for routine cases |
| VPN support | VPN client issue, remote access failure, certificate problem | Network Services | 1 business day after required details are provided |
| MFA support | New phone, lost authenticator, failed push approval, backup method setup | Identity and Security | Same business day for verified users |
| Standard software | Install approved software, update, uninstall, license assignment | Endpoint Support | 2 business days |
| Non-standard software | New tool request, trial request, exception to approved catalog | IT Service Management | See Internal Software Request Process |
| Hardware request | Laptop, monitor, docking station, headset, keyboard, mouse | Asset Management | 3 to 10 business days depending on stock |
| Collaboration support | Teams, SharePoint, shared mailbox, distribution group | Collaboration Services | 1 to 3 business days |
| Printer and office IT | Printer mapping, badge printing, office network issue | Local IT | 1 to 5 business days |
| Security concern | Phishing, malware suspicion, lost device, credential compromise | Security Operations | Immediate triage |

## 4. Incident Priority Levels

The service desk assigns the priority based on impact, urgency, scope, and business risk. Employees should describe impact clearly, but the service desk owns final priority classification.

| Priority | Definition | Examples | Initial response target | Update cadence |
|---|---|---|---|---|
| P1 - Critical | Major business outage, high security risk, or multiple business units unable to work | Corporate VPN outage, identity provider outage, suspected ransomware, production collaboration platform unavailable | 15 minutes, 24x7 | Every 30 minutes until stabilized |
| P2 - High | Important service degraded or a team blocked, but workarounds may exist | Department file share unavailable, many users cannot authenticate to one service, executive laptop failure before critical meeting | 1 business hour | Every 2 business hours |
| P3 - Medium | Single user blocked or standard service impaired | One employee cannot connect to VPN, laptop will not boot, standard software install failure | 4 business hours | Daily on business days |
| P4 - Low | How-to question, minor issue, planned service request, or no immediate business impact | Peripheral request, account attribute update, routine software question | 1 business day | At major status changes |

If an issue appears to involve phishing, malware, data exposure, credential compromise, or lost equipment, the service desk must evaluate whether the Internal Security Escalation Matrix applies, even if the user selected a normal IT category.

---

## 5. Standard Response Expectations

An initial response confirms ownership, asks for missing information, and provides either a next action or a target time for the next update. It does not always mean the issue is resolved.

For incidents, the target is restoration of service. For requests, the target is fulfillment after required approvals, inventory checks, and security reviews are complete. Waiting for user information, manager approval, vendor response, procurement, or shipment pauses the fulfillment clock.

### Service Desk Commitments

- Acknowledge each ticket according to priority.
- Record clear status notes and next actions.
- Ask only for information required to diagnose or fulfill the request.
- Protect confidential information and avoid collecting passwords.
- Escalate tickets when ownership, urgency, or security risk requires it.
- Close tickets only after resolution is communicated or after documented attempts to contact the user.

### Employee Commitments

- Use the service portal whenever possible.
- Provide business impact, device name, location, screenshots, timestamps, and error messages.
- Remain reachable for urgent troubleshooting.
- Do not share passwords, MFA codes, recovery codes, or confidential customer data in tickets.
- Update the ticket if impact changes.

## 6. Common Support Services

### Laptop Support

Laptop support includes operating system issues, device performance, hardware failure, docking station behavior, encryption status, endpoint protection status, and standard image problems. The employee must provide the asset tag, device name, operating system version if known, office or remote location, and whether a loaner device is needed.

If the laptop is lost, stolen, infected, or suspected to contain exposed confidential information, the service desk must route the case through the security escalation process before standard repair or replacement continues.

### Account Support

Account support includes password reset, locked account, expired password, mailbox access, name changes, group membership questions, and account synchronization issues. Identity verification is required before any credential or MFA reset.

The service desk may verify the employee using manager confirmation, HR record comparison, call-back to a registered phone number, or a video call with government ID where permitted by local policy.

### VPN Support

VPN support includes client installation, connection failures, certificate renewal, split tunnel issues, and remote access performance. The employee must provide the VPN client version, network location, exact error text, timestamp, and whether the issue affects other networks.

The service desk must not bypass MFA or device compliance checks to restore VPN access. Exceptions require security approval.

### MFA Support

MFA support includes device replacement, authenticator app registration, backup method review, failed push notifications, and suspicious MFA prompts. A suspicious or unexpected MFA prompt is treated as a possible credential compromise and escalated to Security Operations.

### Software Support

The service desk supports installation and basic troubleshooting for approved standard software. Non-standard software requires the Internal Software Request Process, including manager approval, security review, license review, and data classification review where applicable.

### Hardware Request Process

Hardware requests must include business justification, employee role, office location, cost center, manager approval, and whether the request is for new equipment, replacement, or temporary loan. Asset Management checks stock first. If procurement is required, the requester receives an estimated delivery date after supplier confirmation.

---

## 7. Required Information When Opening a Request

| Field | Required for | Description |
|---|---|---|
| Requester name and employee ID | All tickets | Person who needs support |
| Preferred contact method | All tickets | Phone, chat, email, or portal |
| Business impact | Incidents and urgent requests | What work is blocked and who is affected |
| Location | Device, network, and walk-up support | Office, home, country, or travel location |
| Device name or asset tag | Laptop, VPN, endpoint software, hardware | Usually printed on the asset label or visible in device settings |
| Error message and screenshot | Incidents | Exact text, not a summary |
| Timestamp and timezone | Incidents | When the issue started or repeated |
| Category and requested outcome | All requests | What the user is asking IT to do |
| Manager approval | Hardware, non-standard software, privileged access | Approval may be captured in the workflow |
| Data involved | Security, software, access, collaboration | Data classification and example record type if relevant |

Tickets with missing critical information remain in "Waiting for Requester" until the information is provided.

## 8. Escalation Rules

The service desk escalates a ticket when one or more of the following conditions apply:

- The issue is P1 or urgent P2.
- The case involves suspected phishing, malware, ransomware, credential compromise, data exposure, or lost/stolen equipment.
- The service desk cannot resolve the issue within the expected support path.
- The user is a VIP or supports a time-sensitive executive, board, audit, legal, or customer commitment.
- The ticket requires approval or action from a specialist team.
- More than one business unit is affected.
- The same issue is reported by five or more users within one business hour.

Escalation must include the ticket number, current priority, affected users, business impact, troubleshooting already completed, logs or screenshots collected, and the recommended next action.

## 9. Example Employee Instructions

### Example: Laptop Will Not Boot

Open a laptop support incident and include the asset tag, current location, whether power lights appear, any screen message, whether the device was recently dropped or updated, and whether you need a loaner device today.

### Example: New Phone for MFA

Open an MFA support request before wiping the old phone if possible. Include your employee ID, preferred call-back number, device type, and whether you still have access to any existing MFA method.

### Example: VPN Fails While Traveling

Open a VPN support incident and include your country, network type, VPN client version, error text, timestamp, and whether other websites work from the same connection.

## 10. Version History

| Version | Date | Author | Notes |
|---|---|---|---|
| 1.0 | 2026-01-10 | IT Service Management | Initial catalog for Comtrade Demo Enterprise |
| 1.1 | 2026-02-01 | IT Service Management | Added priority update cadence and required information table |
