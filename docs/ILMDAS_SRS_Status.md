# IQQO-ILMDAS-SRS-001 v1.0 — implementation status

This file tracks only the requirements touched by the notification delivery work.
It is not a full SRS status register. The baselines remain the BRS and
IQQO-ILMDAS-SRS-001 v1.0; no approval is implied here.

| Requirement | Status | Evidence or gap |
|---|---|---|
| FR-CIR-011 — due-date reminders by email and SMS | **Partial** | Email delivery is implemented through Django's `EMAIL_BACKEND`: Mailpit captures mail in local development, and Brevo delivers over its HTTPS API via `django-anymail` in staging/production. **SMS is not implemented.** |
| BRULE-011 — notification provider selection | **Open for SMS** | Email provider is configuration-only and Brevo is the staging/production recommendation. SMS provider is not approved; Brevo SMS needs its own assessment. |
| BRULE-008 — retention and personal data | **Applied to delivery** | Notification records store recipient, template, status, error class, and timestamps, but no message body. Delivery logs contain no recipient address or reset secret. |
| FR-SEC-002 / FR-SEC-004 — password reset | **Implemented** | One-time reset links are emailed, tokens are stored only as SHA-256 digests, and account existence is hidden outside an explicit local-development opt-in. Production sends in a worker thread so response time does not reveal whether the account exists. |

## Email delivery

Email is delivered. Local development uses Mailpit, which captures messages at
`http://localhost:8025` and does not deliver them. Real Brevo delivery is proven only
by `send_test_email` in staging, followed by an inbox check and a matching event in
the Brevo dashboard. The Anymail test backend verifies wiring without sending a
message.

Before production, the IQQO sending domain must have SPF, DKIM, and DMARC records,
and the Brevo data-processing terms must be accepted.

## Localization review

The reset copy exists in English, Afaan Oromoo, and Amharic, and tests assert that
every key is present and does not fall back to English. Existence is not proof of
quality: an IQQO subject-matter expert must review the Afaan Oromoo and Amharic
wording before production.

Delivery-status webhooks are not implemented. If they are added later, verify Brevo's
webhook signature before any state change, and keep the payload out of logs.

## Work item: SMS notification delivery

**ID (local backlog):** ILMDAS-SMS-001 — file as a GitHub issue when repository
write credentials are available.

**Why:** FR-CIR-011 requires SMS as well as email. Anymail covers email only, so
Brevo's SMS API needs a separate integration.

**Scope:**

- Choose and approve an SMS provider under BRULE-011.
- Check whether the provider delivers to Ethiopian mobile numbers and what sender-ID
  registration is required. This check can decide whether Brevo SMS is usable.
- Confirm pricing at expected loan/reminder volume and review data-processing terms
  under BRULE-008.
- Add a delivery boundary for SMS that records attempts without message content.
- Verify real delivery in staging, then in production.

**Status:** Not started. Email delivery does not satisfy FR-CIR-011 on its own.
