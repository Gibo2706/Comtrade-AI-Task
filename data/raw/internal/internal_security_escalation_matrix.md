# Internal Security Escalation Matrix

| Field | Value |
|---|---|
| Company | Comtrade Demo Enterprise |
| Document ID | CDE-SEC-ESC-001 |
| Version | 1.0 |
| Effective date | 2026-03-15 |
| Owner | Security Operations |
| Audience | All employees, contractors, managers, service desk agents, security analysts |
| Confidentiality | Internal |
| Review cycle | Quarterly |

## 1. Purpose

This document explains how employees and service desk agents escalate suspected security incidents at Comtrade Demo Enterprise. It covers common scenarios such as phishing, malware, lost devices, accidental data sharing, credential compromise, and ransomware suspicion.

Security incidents must be reported quickly. Early reporting helps Security Operations contain harm, preserve evidence, protect users, and meet contractual or regulatory notification obligations.

## 2. When to Report

Report immediately if any of the following occurs:

- You clicked a suspicious link or opened an unexpected attachment.
- You entered credentials into a suspicious page.
- You approved an MFA prompt that you did not initiate.
- You suspect malware, ransomware, or unusual device behavior.
- A laptop, phone, badge, token, or storage device is lost or stolen.
- You sent internal, confidential, customer, employee, or regulated data to the wrong recipient.
- You discovered unauthorized access to a system, repository, mailbox, or shared drive.
- You are unsure whether an event is a security issue.

When in doubt, report. Security Operations would rather close a false alarm than miss an early warning.

---

## 3. Security Severity Levels

| Severity | Definition | Examples | Reporting timeframe |
|---|---|---|---|
| SEV1 - Critical | Active or likely compromise with major business, data, legal, or operational impact | Ransomware suspicion, confirmed credential theft for privileged account, malware spreading, public exposure of confidential data | Immediately by phone and ticket |
| SEV2 - High | Security event with credible risk but limited confirmed impact | Phishing link clicked, suspicious MFA approval, lost encrypted laptop, accidental sharing of confidential data with external party | Within 30 minutes |
| SEV3 - Medium | Suspicious activity requiring investigation, no confirmed compromise | User reports suspicious email before clicking, endpoint alert isolated to one device, minor permission anomaly | Within 4 business hours |
| SEV4 - Low | Security question, awareness report, or low-risk policy exception | Suspicious email reported without interaction, request for security guidance | Within 1 business day |

Security Operations may raise or lower severity after investigation. Service desk agents must not downgrade a security report without Security Operations confirmation.

## 4. Who to Contact

| Situation | Primary contact | Backup contact | Required channel |
|---|---|---|---|
| SEV1 incident | Security Operations on-call | IT Major Incident Manager | Phone plus security ticket |
| Phishing or credential concern | Security Operations queue | Identity team | Security ticket |
| Lost or stolen laptop | Service desk and Security Operations | Asset Management | Phone for stolen device, ticket for all cases |
| Lost mobile device | Service desk and Security Operations | Mobile Device Management admin | Ticket, phone if device contains confidential data |
| Accidental data sharing | Security Operations | Legal and Privacy if requested by Security | Security ticket |
| Ransomware suspicion | Security Operations on-call | IT Major Incident Manager | Phone immediately |

Employees must not contact external regulators, customers, law enforcement, vendors, or media about a suspected incident unless Legal, Privacy, or Security leadership explicitly instructs them to do so.

---

## 5. Scenario Procedures

### 5.1 Phishing Link Clicked

If an employee clicked a suspicious link, opened an unexpected attachment, or entered information on a suspicious page:

1. Stop interacting with the message or website.
2. Do not delete the email.
3. Disconnect from VPN if instructed by Security Operations, but do not power off the device unless asked.
4. Report through the phishing reporting button if available.
5. Open a security ticket or call the service desk if credentials were entered.
6. Include the sender address, subject, time received, link clicked, attachment name, and whether credentials or MFA codes were entered.

Service desk agents must classify credential entry or suspicious MFA approval as at least SEV2 and notify Security Operations immediately.

### 5.2 Suspected Malware

Signs of suspected malware include unexpected pop-ups, antivirus alerts, unknown software installation, browser redirects, command windows opening unexpectedly, or the device running unusually hot after a suspicious action.

Employee actions:

1. Disconnect from external storage and stop using the device for business work.
2. Keep the device powered on unless instructed otherwise.
3. Do not run cleanup tools or reinstall software.
4. Call the service desk if business-critical work is affected.
5. Provide screenshots, alert text, time observed, and recent downloads or email attachments.

Security Operations determines isolation, forensic collection, and rebuild requirements.

### 5.3 Lost or Stolen Laptop

Report a lost or stolen laptop immediately. A stolen laptop in a car, airport, hotel, public transport, or customer site is treated as at least SEV2 until Security Operations confirms encryption, lock status, and data exposure risk.

Required information:

- Employee name and contact number.
- Asset tag and device name if known.
- Last known location and time.
- Whether the device was powered on, logged in, or unlocked.
- Whether confidential, customer, regulated, or source code data may have been stored locally.
- Police report number if theft was reported to local authorities.

Asset Management handles replacement only after Security Operations records containment actions.

### 5.4 Lost Mobile Device

Report lost phones and tablets that access company email, authenticator apps, collaboration tools, repositories, or customer systems. Mobile Device Management may remotely lock or wipe the device.

Employees must provide the phone number, device type, operating system if known, last known location, whether biometric lock was enabled, whether company email was active, and whether MFA approval could be generated from the device.

### 5.5 Accidental Data Sharing

Accidental data sharing includes sending files to the wrong person, sharing a link too broadly, posting confidential data in a chat channel, attaching the wrong file, or granting access to a repository or folder incorrectly.

Immediate steps:

1. Do not attempt to hide the mistake.
2. Revoke the link or permission if you can do so without deleting evidence.
3. Open a security ticket and describe the data shared.
4. Identify recipients, timestamps, link settings, file names, and data classification.
5. Preserve the original message or sharing audit trail.

Security Operations coordinates with Legal, Privacy, HR, Customer Success, or the data owner when notification assessment is required.

### 5.6 Credential Compromise

Credential compromise is suspected when a password is entered into an unknown site, an MFA prompt is approved unexpectedly, account activity is unfamiliar, or a password manager reports exposure.

The employee must call the service desk if the account is privileged, used for production, used for customer data, or used for financial approval. The identity team may reset passwords, revoke sessions, rotate tokens, and require device review.

### 5.7 Ransomware Suspicion

Ransomware suspicion includes ransom notes, files renamed unexpectedly, mass file encryption, sudden inability to access shared folders, or multiple users reporting similar file corruption.

Do not reboot, shut down, wipe, or attempt to restore from backup unless Security Operations instructs you. Immediately call the Security Operations on-call number and the service desk. Preserve the screen state and disconnect network access only if directed.

---

## 6. What Not To Do

- Do not delete suspicious emails, files, logs, chat messages, or browser history.
- Do not forward suspicious attachments to colleagues.
- Do not approve MFA prompts to "make them go away".
- Do not contact suspected attackers.
- Do not pay ransoms or discuss payment.
- Do not post screenshots of incidents in public channels.
- Do not connect a suspected infected device to office networks, USB drives, or shared printers.
- Do not make public statements about security events.

## 7. Escalation Matrix

| Trigger | Minimum severity | Service desk action | Security action | Other teams |
|---|---|---|---|---|
| Phishing email reported, no click | SEV4 | Create ticket, attach email headers if available | Analyze indicators and block if needed | Messaging team |
| Phishing link clicked | SEV2 | Call Security Operations, capture user and device details | Triage account, device, and indicators | Identity, Endpoint |
| Credentials entered | SEV2 | Keep user available, start identity verification | Reset credentials, revoke sessions, review logs | Identity |
| Suspicious MFA approved | SEV2 | Escalate immediately | Investigate account activity and tokens | Identity |
| Suspected malware | SEV2 | Collect symptoms, avoid cleanup | Isolate device, collect evidence | Endpoint |
| Lost encrypted laptop | SEV2 | Record asset and location details | Confirm encryption and remote actions | Asset Management |
| Lost unencrypted device | SEV1 | Call Security on-call | Lead incident and notification assessment | Legal, Privacy |
| Accidental confidential data sharing | SEV2 | Capture recipients and files | Assess exposure and containment | Legal, Privacy, Data Owner |
| Ransomware indicators | SEV1 | Call Security and Major Incident Manager | Lead containment and crisis response | Infrastructure, Legal, Communications |

## 8. Example Employee Instructions

### Example: I Clicked a Link

"I clicked a link in an email at 10:15 CET. The page looked like Microsoft login. I typed my username but did not type my password. I did not approve MFA. The email subject was 'Shared document for review' and the sender was outside the company."

### Example: I Sent a File to the Wrong Person

"At 14:05 CET I sent a spreadsheet named customer_renewals_q2.xlsx to an external recipient by mistake. The file contains customer names, renewal dates, and contract values. I recalled the message and removed the sharing link, but I do not know whether the recipient opened it."

### Example: I See a Ransom Note

"A text file named RECOVER-FILES appeared on my desktop and shared folder files have new extensions. I stopped using the laptop and called the service desk. I have not rebooted the device."

## 9. Version History

| Version | Date | Author | Notes |
|---|---|---|---|
| 1.0 | 2026-03-15 | Security Operations | Initial escalation matrix |
