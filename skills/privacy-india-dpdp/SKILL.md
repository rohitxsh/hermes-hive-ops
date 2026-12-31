---
name: privacy-india-dpdp
description: Use when reviewing Indian personal data, consent, Aadhaar, retention, deletion, legal requests, breaches or store privacy disclosures.
version: 0.1.0
author: Rohit Shrivastava (rohitxsh), Hermes Agent
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [privacy, dpdp, india, compliance, consent, retention, security]
    related_skills: [app-store-release, crash-reporting, security-audit]
---

# Privacy for India (DPDP Act)

## When to Use

Use for product design, implementation reviews, privacy notices and store disclosures involving Indian users,
including identity checks, children's data, complaints, deletion, and incident handling.

Check the scope of India's Digital Personal Data Protection Act and Rules for the service and processing at issue.
Map each relevant provision to its official commencement and distinguish current duties from scheduled duties;
plan for both without treating a future provision as already in force. This is an engineering checklist, **not legal
advice**: give the company's owners and counsel the facts they need to decide legal basis, retention periods,
identity-document handling and cross-border transfers.

## 1. Map the data first

For every screen, API, table, log, analytics or crash event and third-party SDK, record: the personal data items,
the purpose, the legal basis (consent, or a listed legitimate use), who can read it, where it is stored (region,
provider), how long it is kept and how it is deleted. Keep the map in the repo; every feature PR that touches
personal data updates it.

## 2. Checklist

- **Notice** before or at collection: an itemised list of the data and why, how to withdraw consent, how to use the
  rights below, and how to complain to the Data Protection Board. Plain language; English plus the user's language
  where the app supports it.
- **Consent**: free, specific, informed and an affirmative act (no pre-ticked boxes, no bundling with unrelated
  purposes). Withdrawing must be as easy as giving it, and stops the processing.
- **Minimise and limit**: collect only what the purpose needs; don't reuse data for a new purpose without a basis.
- **Rights**: access, correction, erasure and grievance redressal with a named contact and a response time; a way to
  nominate someone. Account deletion must really erase or anonymise data, except what the law requires keeping.
- **Retention**: define a purpose, deletion trigger and maximum period for each field; delete when the purpose is
  served or consent is withdrawn, subject to a documented legal obligation or hold. Map statutory security and
  processing-log duties to the exact fields and effective provisions, and reconcile them with issuer restrictions
  before real-data use. A duty to keep certain records or logs does not authorise collecting or keeping every raw
  document. Plan deletion across processors and backups, not just the primary table.
- **Complaints and lawful requests**: keep the minimum records needed to explain what happened in the service, not an
  identity or location archive. Separate routine deletion, a case-specific hold on lawfully held records, and authority
  to disclose; a complaint can justify review without entitling anyone to another user's data. Use the
  [complaint-evidence workflow](references/complaint-evidence.md) for the field schedule, legal checks and export drill.
- **Security safeguards**: encryption in transit and at rest, access control (RLS and least privilege), masking in
  logs, monitoring, backups, and processor contracts that bind vendors to the same rules.
- **Breach**: a written plan to inform the Data Protection Board and each affected person without delay, with the
  details the Rules require; CERT-In's cyber-incident reporting rules apply alongside (short reporting window).
- **Children** (under 18): verifiable parental consent; no tracking, behavioural monitoring or targeted ads aimed at
  children. If the service isn't meant for children, say so and check age at sign-up.
- **Identity documents and Aadhaar**: identify the exact verification route and read its operative rules and binding
  issuer/requester and provider terms before proposing storage. Map what the API returns separately from what the app
  may process or retain. Default to no durable raw identifiers, documents, portraits, QR/XML payloads or raw responses;
  keep approved inputs transient and out of logs, caches, analytics and backups. Propose an app-generated result and
  minimum consent/audit record only after checking the route permits their retention; document the purpose, deletion
  trigger and access controls for each field. Masked identifiers, hashes and provider references can still identify a
  person; a reusable access token is a credential, not an audit receipt. Consent, masking or encryption does not make
  a prohibited field or transaction-only document retainable. If the team wants evidence for disputes, distinguish
  reconstructing the decision (method, outcome, reason, consent scope and rule version) from re-examining the original
  document. State what the approved record cannot prove; an unresolved need to re-examine a document is not permission
  to archive it. Get the permitted fields and retention signed off by the owners and counsel before real-data use.
- **Third parties**: list every SDK and service that receives personal data (crash reporting, analytics, email/SMS,
  maps, payments) with what it gets; match the store privacy forms and the notice to this list.

## 3. Output

A short privacy review per feature (data map delta, checklist results, open questions for the owners) and, before
launch, a consolidated notice draft and data map for the owners and their counsel to approve.
