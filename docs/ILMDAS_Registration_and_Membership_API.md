# Registration and membership API (ILMDAS-549)

This document covers how accounts are created and how a guest becomes a member. Jira: ILMDAS-549, subtasks ILMDAS-550 to 555. Requirements: FR-MEM-002 and FR-MEM-006.

All paths are under `/api/v1/`. Errors use the shared error format (`code`, `message`, `correlationId`, `errors`). Anonymous `POST` endpoints need the CSRF cookie and the `X-CSRFToken` header. Get the cookie from `GET auth/csrf/`.

## Roles and account status

- **Every new account gets the `guest` role.** A guest can use public discovery and their own account pages. Existing accounts kept their roles when `guest` was added.
- **Only an approved membership grants `member`.** The member role is removed again when the membership expires. The role API (`POST users/{id}/roles/`) refuses `member` and `guest` (`400`), and `DELETE users/{id}/roles/member/` refuses a member role that came from a subscription (`409`). A member role assigned by hand before this rule can still be removed. Use the `apps.membership.permissions.IsMember` permission on member-only endpoints, such as borrowing.
- **Pending accounts can't sign in.** Self-registered accounts and staff invites start as `pending`. They become `active` when the email is verified or the invite is accepted.

## Staff accounts (system administrator only)

| Method and path | Body | Result |
|---|---|---|
| `POST users/staff/` | `username`, `email`, `first_name`, `last_name`, `roles` (one or more of `system_administrator`, `librarian`, `digital_archivist`, `journal_editor`, `manager`, `integration_administrator`) | `201`. A pending account with no usable password. An invite email is sent. |
| `POST auth/invite/accept/` (anonymous) | `uid`, `token` (from the invite link), `password` | `200`. The password is set and the account is active. |

`guest` and `member` can't be granted here. If the username or email is already taken, the API returns one generic error that doesn't say which one.

## Self-registration (anonymous, rate-limited)

| Method and path | Body | Result |
|---|---|---|
| `POST auth/register/` | `username`, `email`, `first_name`, `last_name` (optional), `password`, `accept_terms: true` | `201`. A pending account. A verification email is sent. |
| `POST auth/verify-email/` | `uid`, `token` (from the link) | `200`. The account is an active guest. |
| `POST auth/verify-email/resend/` | `email` | `200` with the same answer whether or not the email exists. |

Links can be used once, and expire after `ACCOUNT_LINK_TIMEOUT_SECONDS` (3 days by default). The rate limit is the `registration` scope: 10 per hour per IP address.

The links point at `FRONTEND_BASE_URL`: `/accept-invite?uid=…&token=…` and `/verify-email?uid=…&token=…`. The frontend posts the `uid` and `token` back to the endpoints above.

## Membership plans

| Method and path | Who | Notes |
|---|---|---|
| `GET membership/plans/` | Anyone | Active plans only. Each has `price`, `currency` (ETB or USD), `price_display` (e.g. `ETB 1,250.00`), `duration_months`, `loan_limit`, `restricted_archive_access`, `benefits` and `requires_documents`. |
| `GET`, `POST membership/manage/plans/`<br>`GET`, `PUT`, `PATCH membership/manage/plans/{id}/` | Manager, system administrator | Retire a plan with `is_active: false`. Plans can't be deleted. |

Membership plans are also the member categories (ILMDAS-33). Plan prices are [TBC] in the SRS (ILMDAS-117).

## Member register (librarian, manager, system administrator)

Subscribing is what makes someone a member. A member record is created when a paid
membership request is approved (`POST membership/manage/requests/{id}/approve/`), and it
always belongs to the account that subscribed. Staff can't create one by hand. The server
generates `member_number` (for example `MBR-2026-000042`) and `digital_id` (for example
`DIG-…`). Both are stable and can't be changed through the API.

- **Renewal** (a later approval for the same account) keeps the same record and
  identifiers. It moves `category` to the new plan and makes an `inactive` member
  `active` again. A `suspended` member stays suspended.
- **Expiry** (`expire_memberships`) sets an `active` member to `inactive` when the
  account has no other current subscription.

| Method and path | Body | Notes |
|---|---|---|
| `GET membership/manage/members/` | | The register, newest first. `email` and `phone` follow the contact rules: full for librarians and system administrators, masked for other member-manager roles. Names stay visible. |
| `GET membership/manage/members/{id}/` | | Full member details for staff, including the unmasked contact fields, because it feeds the edit form. |
| `PUT`, `PATCH membership/manage/members/{id}/` | Any of `first_name`, `last_name`, `email`, `phone`, `status` (`active`, `suspended` or `inactive`) | Updates the profile or status. `member_number`, `digital_id`, `category` (follows the approved plan) and `user` are read-only. |

`POST membership/manage/members/` returns `405`. A change that alters nothing is not
audited.

## Member directory and contact visibility (ILMDAS-36)

Contact data follows one rule in `apps.accounts.contact_visibility`, shared by every
endpoint that serializes a member:

- An unauthenticated caller gets the contact fields omitted entirely.
- A signed-in account viewing another member gets masked values.
- A member viewing their own record gets full values.
- A librarian or system administrator gets full values.
- A manager or any other staff role gets masked values.
- Only the last two digits of a phone number stay visible, and only the first two
  characters of an email's local part. Names are reduced to the first initial.

| Method and path | Who | Notes |
|---|---|---|
| `GET members/` | Signed-in account | Active accounts with the `member` role. `?search=` matches username, name or email. Contact fields follow the rule above; pending, suspended, inactive and deactivated accounts are left out. |
| `GET members/{id}/` | Signed-in account | `404` unless the target has the `member` role, so staff and administrator accounts can't be read through this route. `status` and `roles` are included only for the member themselves and authorized staff. |

The staff register list in the previous section uses the same rule. Masked values are a
backend decision; the frontend's `MaskedContact` badge is a display hint only.

## Membership requests

| Method and path | Who | Notes |
|---|---|---|
| `POST membership/requests/` | Signed-in account | Body: `{"plan": "<slug>"}`. Status `awaiting_payment`. The price is fixed when the request is made. An account can have one open request at a time, and none while it has a current membership. |
| `POST membership/requests/{id}/documents/` | The request's owner | Multipart field `file`: PDF, JPEG or PNG, up to 5 MB, at most 5 per request. The type is checked from the file content. |
| `GET membership/me/` | Signed-in account | `isMember` (true only while a subscription is current; the member role can't be assigned by hand), the current `subscription`, `member` (`member_number`, `digital_id`, `status`, or `null` before the first approval), and the account's `requests`. |
| `GET membership/me/profile/` | Signed-in account | The caller's own profile (ILMDAS-35), read-only: `account`, `isMember`, `member` (`member_number`, `digital_id`, `first_name`, `last_name`, `email`, `phone`, `category`, `category_name`, `status`, `created_at`; `null` before the first approval, and kept after the subscription expires, when `isMember` is `false`), current `subscription`, and `loans` (`active`, `history`; empty until circulation adds loans). It takes no member id and ignores any in the query string. Sent with `Cache-Control: no-store`. Other methods return `405`. |

## Staff approval queue (librarian, manager, system administrator)

| Method and path | Body | Notes |
|---|---|---|
| `GET membership/manage/requests/?status=` | | Default `awaiting_approval`. The other statuses are `awaiting_payment`, `approved` and `rejected`. |
| `POST membership/manage/requests/{id}/payment/` | `method` (`cash`, `bank_transfer`, `telebirr`, `cbe_birr`, `card`, `other`), `reference` | Records the payment by hand. Status becomes `awaiting_approval`. |
| `POST membership/manage/requests/{id}/approve/` | | Needs a recorded payment, plus at least one document if the plan requires documents. Starts the subscription, grants `member`, and creates or renews the member record. Staff can't approve their own request (`403`); another approver must. |
| `POST membership/manage/requests/{id}/reject/` | `reason` | The account stays a guest. If the request was already paid, refunds follow ILMDAS-118. |

The payment providers (Telebirr, CBE Birr and cards, ILMDAS-544 to 546) will call `apps.membership.services.record_payment` from their verified callbacks. That is the same function that staff use today.

## Expiry

Run `python manage.py expire_memberships` daily, for example from cron. It ends subscriptions whose period is over and removes the member role, unless the account has another current subscription. Running it more than once is safe. Renewal is ILMDAS-547.

## Audit events

| Area | Events |
|---|---|
| Accounts | `account.staff.created`, `account.invite.accepted`, `account.registered`, `account.email_verified` |
| Roles | `role.assigned` (from staff registration and from approval) |
| Plans | `membership.plan.created`, `membership.plan.updated`, `membership.plan.retired` |
| Members | `member.registered` (on first approval), `member.updated` (staff edits, renewal) — identifiers only; names and contact details are not recorded |
| Requests | `membership.requested`, `membership.document_uploaded`, `membership.payment_recorded`, `membership.approved`, `membership.rejected` |
| Expiry | `membership.expired` |

## Email settings

Emails go through Django's email backend, which is the provider adapter. The provider itself is decision ILMDAS-119.

| Environment | Default backend |
|---|---|
| Development | Console: emails are printed in the backend logs (`docker compose -f docker-compose.dev.yml logs -f backend`). |
| Production | SMTP |

The settings are `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL`, `FRONTEND_BASE_URL` and `ACCOUNT_LINK_TIMEOUT_SECONDS`. They are listed in `backend/.env.example`.
