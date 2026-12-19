# IQQO-ILMDAS-SRS-001 v1.0 — implementation status

This file records the requirements touched by the notification delivery work, the
catalogue/security review findings (Tasks A–E) and the first-version e-book metadata
model. It is not a full SRS status register. The baselines remain the BRS and
IQQO-ILMDAS-SRS-001 v1.0; no approval is implied here.

## Notification delivery

| Requirement | Status | Evidence or gap |
|---|---|---|
| FR-CIR-011 — due-date reminders by email and SMS | **Partial** | Email delivery is implemented through Django's `EMAIL_BACKEND`: Mailpit captures mail in local development, and Brevo delivers over its HTTPS API via `django-anymail` in staging/production. **SMS is not implemented.** |
| BRULE-011 — notification provider selection | **Open for SMS** | Email provider is configuration-only and Brevo is the staging/production recommendation. SMS provider is not approved; Brevo SMS needs its own assessment. |
| BRULE-008 — retention and personal data | **Applied to delivery** | Notification records store recipient, template, status, error class, and timestamps, but no message body. Delivery logs contain no recipient address or reset secret. |
| FR-SEC-002 / FR-SEC-004 — password reset | **Implemented** | One-time reset links are emailed, tokens are stored only as SHA-256 digests, and account existence is hidden outside an explicit local-development opt-in. Production sends in a worker thread so response time does not reveal whether the account exists. |

### Email delivery

Email is delivered. Local development uses Mailpit, which captures messages at
`http://localhost:8025` and does not deliver them. Real Brevo delivery is proven only
by `send_test_email` in staging, followed by an inbox check and a matching event in
the Brevo dashboard. The Anymail test backend verifies wiring without sending a
message.

Before production, the IQQO sending domain must have SPF, DKIM, and DMARC records,
and the Brevo data-processing terms must be accepted.

### Localization review

The reset copy exists in English, Afaan Oromoo, and Amharic, and tests assert that
every key is present and does not fall back to English. Existence is not proof of
quality: an IQQO subject-matter expert must review the Afaan Oromoo and Amharic
wording before production.

Delivery-status webhooks are not implemented. If they are added later, verify Brevo's
webhook signature before any state change, and keep the payload out of logs.

### Work item: SMS notification delivery

**ID (local backlog):** ILMDAS-SMS-001 — tracked as GitHub issue #22.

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

## Catalogue, access and security review (Tasks A–E)

| Requirement | Status | Evidence or gap |
|---|---|---|
| Task A — validate staff sessions against the backend | **Implemented** | Frontend staff guards and middleware validate the session through `/api/v1/auth/me/`; a forged `sessionid` cannot reach `/staff` (`frontend/src/lib/auth.ts`, `frontend/src/middleware.ts`, `frontend/src/middleware.test.ts`, e2e staff redirects). |
| Task A — restrict archive object references | **Implemented** | `ObjectDetailView.reference` is returned only to superusers, digital archivists and system administrators (`apps/core/views.py`; `test_platform.py`). |
| Task A — non-production probes and anonymous health | **Implemented** | `/api/v1/contract/*` returns 404 in production; anonymous `/api/v1/health/` exposes only overall `status` (`test_platform.py`). |
| Task A — close the upload key race | **Implemented** | Client-supplied `objectKey` is rejected; keys are server-generated; storage uses a conditional create (`IfNoneMatch="*"`); conflicts return 409 and database failure rolls back the stored object (`apps/core/views.py`, `apps/core/storage.py`, `test_platform.py`). |
| Task A — malware scanning and publishing gate | **Implemented (ClamAV / clamd)** | Digital-object, storage, cover and membership-document uploads are scanned with the configured ClamAV daemon over INSTREAM (`AV_SCANNER_HOST`/`AV_SCANNER_PORT` or `AV_SCANNER_SOCKET`, `AV_SCANNER_TIMEOUT`) and files stream in bounded chunks. Only a real `OK` reply records `clean`; `FOUND` rejects the upload before storage with the detected signature; an unavailable, unconfigured or erroring engine records `pending` and never claims clean. The EICAR test signature is rejected locally as defence in depth. Publishing raises `scan_not_clean` while any stored digital object with a file is not `clean`; archivists can re-run the engine with `POST /api/v1/archive/objects/<id>/rescan/`. Development Compose starts a pinned ClamAV service, and production must point at a reachable `clamd` with current signatures (`apps/core/scanner.py`, `apps/archive/services.py`, `apps/catalogue/services.py`, `apps/membership/services.py`). |
| Task A — cross-origin staging cookies and CORS | **Implemented** | Production/staging defaults to `SameSite=None` session and CSRF cookies with `Secure`, credentialed CORS plus exposed headers, and trusted CSRF origins matching allowed origins; cookie/domain settings are configurable via `.env.example` names (`config/settings/base.py`, `production.py`, `test_staging_cross_origin_cookie_and_cors_configuration`). |
| Task B — configurable resource types | **Implemented** | `ResourceType` has immutable `code`, name, physical/digital flags, allowed formats, default access, active flag and sort order. Administrator-only `/api/v1/catalogue/manage/types/` supports create/edit/retire, never DELETE; every change writes `catalogue.type.created/updated/retired` audit records. |
| Task B — configurable categories | **Implemented** | `ResourceCategory` has immutable `code`, name, DDC reference, optional parent with cycle rejection, active flag and sort order. Catalogue-staff-only `/api/v1/catalogue/manage/categories/` supports create/edit/retire and audits `catalogue.category.*`; retired categories cannot be newly assigned while existing records stay valid. |
| Task B — configured values, no production seed | **Implemented** | New configurable flows read configured active rows for public options (`/api/v1/catalogue/options/`), staff metadata (`/api/v1/catalogue/resources/metadata/`), validation and UI. The taxonomy migration seeds nothing; `seed_catalogue_taxonomy` is development/demo only and idempotent. Legacy defaults are used only while configured tables are empty or for offline sample mode. |
| Task C — extended resource model | **Implemented** | `Resource` adds public `uuid`, creator records with roles, language, canonical Gregorian publication date plus `original_calendar_label`, type FK, category M2M, access level, `created_by`/`updated_by` and timestamps, while preserving legacy fields and compatibility adapters (`catalogue/models.py`, `services.py`, migration `0007`). |
| Task C — physical and digital records | **Implemented** | `PhysicalItem` (barcode, location, status, `circulation_eligible`) is accepted only for physical-capable types; `DigitalObject` (`resource`, `ObjectReference` FK, format, access level, `watermark_required`, `ocr_status`) only for digital-capable types. Invalid material combinations are rejected by model validation and API services. |
| Task C — journal, issue, article and report records | **Implemented** | `Journal`, `Issue` and `Article` expose workflow statuses draft/submitted/approved/published/withdrawn; `Report` adds series, report number, issuing body, period, version and `supersedes` FK. Nested API payloads validate referenced IDs (`catalogue/models.py`, migration `0008`, `test_extended_catalogue.py`). |
| Task D — circulation eligibility | **Implemented** | Loans/holds accept `PhysicalItem` only and use one FR-MEM-004 eligibility check in circulation services. Requesting a physical item for a digital-only resource returns `digital_only_not_loanable`. |
| Task D — plan-gated digital delivery and subject grants | **Implemented** | Delivery evaluates `DigitalObject.access_level` and the caller's plan subject grants server-side over configured and legacy category codes. Subject grants stay separate from object access level; a member without a grant gets 403 for both item API access and direct file/read URLs. |
| Task D — public search fields and facets | **Implemented** | Elasticsearch indexing projects only approved public fields; public filters and facets for Physical, Digital, type and category follow configured type flags (`catalogue/indexing.py`, `public.py`, `views.py`, `core/search.py`). |
| Task E — staff and public catalogue UI | **Implemented** | Staff resource form follows the selected configured resource type with conditional physical/digital/material sections and physical copy registration; public catalogue filters Physical, Digital, type and category from configured lists; styling uses tokens in `frontend/src/app/globals.css`; new public strings exist in en/om/am catalogues and are covered by Jest and Playwright. |

## First-version e-book metadata model

The e-book model extends the existing catalogue `Resource` and archive `DigitalObject`
records instead of replacing them. All fields are served through the catalogue API,
validated by catalogue services, editable on the staff form, and rendered publicly
only where they are approved public metadata.

| Area | Status | Evidence or gap |
|---|---|---|
| Required at registration | **Implemented** | Registering an e-book requires title (and subtitle when present), at least one creator with an `author`, `editor` or `translator` role, resource type, carrier (`text`, `computer`, `online_resource`; defaults to `online_resource`), language (`eng`, `amh`, `orm` ISO 639-2 codes plus legacy `en`, `am`, `om`), publisher, publication year (inferred from the publication date when omitted), acquisition model (`purchased`, `subscription`, `open_access`, `dda`), access scope (`public`, `registered_members`, `on_campus_only`, `staff_only`, kept in step with the access level) and file format (`epub`, `pdf`, `pdf_a`, `other`), plus a stored file or vendor URL before publication. Field-level errors use the standard `{code, message, correlationId}` envelope (`apps/catalogue/models.py`, `services.py`, migration `0009`). |
| Creators and authority records | **Implemented** | `AuthorityRecord` stores persons, organisations and uniform titles with a stable identifier; `ResourceCreator` links creators to an authority record by identifier or database id, or automatically when exactly one authority record matches the creator name. Creator names remain available in the legacy `creator` field for search and list compatibility. |
| Optional metadata added later | **Implemented** | e-ISBN, DOI, OCLC number, edition statement, place of publication, series name and volume, free-text tags (normalised and deduplicated separately from controlled LCSH/MeSH headings), target audience, reading level, LCSH and MeSH headings, DDC and LC classification, summary, table of contents, related print record (self-links rejected), licence statement, Creative Commons URI, vendor contract id, concurrent user limit, loan period, DRM/offline/printing flags and copy quota, embargo and subscription expiry dates, screen-reader/alt-text/tagged-PDF accessibility metadata, WCAG level and cover image reference are stored on `Resource`. Updates validate only supplied fields so legacy blank records remain editable; nonblank required fields cannot be cleared to blank. |
| Staff-only internal control and acquisition fields | **Implemented** | Internal accession number (`accession_number`, indexed for staff lookup), collection/department, acquisition source and non-negative acquisition cost (two decimal places) are stored on `Resource` and editable in the staff-only “Internal acquisition and collection” section. They are omitted from public detail endpoints and search documents. |
| Ownership default and access clarifications | **Implemented** | When ownership is omitted, e-books and digital-only configured resource types default to **Licensed digital** (`licensed_digital`); physical records continue to default to Library owned. The staff form switches ownership to Licensed digital when selecting an e-book or digital-only type and explains that Licensed digital is for licensed/vendor-hosted online resources. **Description** is labelled as the short public landing-page blurb; **Summary** is labelled as the abstract used for search indexing. The form explains that **Access level** is the catalogue tier controlling public visibility and reader group, while **Access scope** is the e-book licence/permission setting mapped to that level. |
| Status workflow and publishing visibility | **Implemented** | `Resource.status` supports `draft`, `pending_review`, `published` and `archived`. Staff actions are `POST /api/v1/catalogue/resources/<id>/submit-review/`, `/publish/`, `/archive/` and `/restore/`; only published records appear in the public catalogue and search index, pending-review records remain staff-visible but non-public, and archived records must be restored before publishing. The staff form shows the current record status in the form header as well as the list and sidebar, with the matching workflow controls. |
| System-generated metadata | **Implemented** | The server assigns the stable `identifier` and public UUID, timestamps and `created_by`/`updated_by`. Uploading a digital object derives file name, MIME type, size, SHA-256, PDF page count, EPUB reflowable/fixed-layout flag, scan status, OCR/full-text index status and the storage object key; these are read-only in the staff form (`apps/archive/models.py`, `services.py`, `serializers.py`, `frontend/src/components/ResourceFiles.tsx`). The original Gregorian date is entered as `Publication date (GC)`; the form automatically fills `Original calendar label (EC)` using the Ethiopian calendar conversion (`YYYY EC`, `YYYY-MM EC` or `YYYY-MM-DD EC`), preserving manual EC edits. Watermark requirements are stored on each `DigitalObject` and enforced when the file is delivered, and authority record IDs accept either the stable identifier or numeric database ID, auto-linking only when exactly one authority record matches the creator name. |
| API, staff form and public display | **Implemented** | `/api/v1/catalogue/resources/` accepts the metadata; `/api/v1/catalogue/resources/metadata/` and `/api/v1/catalogue/options/` expose configured carriers, acquisition models, access scopes, file formats, WCAG levels and creator roles. `EbookMetadataFields` renders the dynamic e-book form section, `ResourceRegistry` validates and syncs access scope/level, and the public detail page renders approved fields (subtitle, publisher, place of publication, series name/volume, free-text tags, target audience, reading level, identifiers, edition, subjects/classification, summary, table of contents, licence/CC link, acquisition/access scope, accessibility/WCAG) in en/om/am. Vendor URL/contract id, storage keys, object references, internal accession/collection/acquisition fields and user metadata are never exposed on public endpoints or in search documents. |
| Access, search and publishing rules | **Implemented** | Public e-book access considers acquisition model and access scope with membership plans and subject grants; open access opens public scope, subscription requires an active plan, registered-members scope requires sign-in, and on-campus/staff scopes remain restricted. Approved public e-book fields are indexed for search. Publishing requires a stored file or vendor URL for e-books and refuses while any stored digital object is not scan-clean (`scan_not_clean`). |
| Tests | **Implemented** | `backend/apps/catalogue/tests/test_ebook_metadata.py` covers required/optional metadata, extended bibliographic/internal fields, ownership defaults, status workflow and public privacy, ISO languages, authority linking, upload-derived metadata, publishing gates, access, list/search and index projections. Frontend Jest tests cover the dynamic e-book panel, required validation, access sync, legacy editing, read-only system metadata, new bibliographic/internal inputs, status/workflow controls, description/summary/access explanations, public detail metadata and translation keys; Playwright e2e remains green. |

### Catalogue API and setup notes

- Taxonomy management: `/api/v1/catalogue/manage/types/` (system administrator) and
  `/api/v1/catalogue/manage/categories/` (catalogue staff roles). Both support
  `GET`, `POST`, `PATCH`/`PUT`; retirement is `PATCH {"active": false}`.
- Catalogue options/metadata: `/api/v1/catalogue/options/` (public active options and
  facets) and `/api/v1/catalogue/resources/metadata/` (staff edit form options).
- Public catalogue filters: `GET /api/v1/catalogue/items/` accepts `type`,
  `category`, `physical` and `digital` alongside existing filters; facets include
  configured physical/digital/type/category vocabularies.
- Physical item registration: `/api/v1/circulation/items/` validates the resource type
  and returns `digital_only_not_loanable` for digital-only records.
- E-book metadata endpoints: the resource list/detail endpoints accept and return the
  fields above; `GET /api/v1/catalogue/resources/metadata/` returns staff option lists
  (`languages`, `carriers`, `acquisition_models`, `access_scopes`, `file_formats`,
  `wcag_levels`, `creator_roles`, configured types/categories/facets), and
  `GET /api/v1/catalogue/items/<id>/` returns only approved public e-book fields.
- `ResourceType.allowed_formats` uses the digital-object format codes (`pdf`, `epub`,
  `image`, `audio`, `video`). PDF/A is an e-book `file_format` value (`pdf_a`) and is
  uploaded under the `pdf` digital-object kind, so a type that allows `pdf` accepts
  PDF/A files.
- Migrations for this change: `catalogue/0007`, `catalogue/0008`, `catalogue/0009`,
  `catalogue/0010`, `archive/0004`, `archive/0005` and `circulation/0004`. Apply with
  `python manage.py migrate`; taxonomy rows and authority records are not seeded by
  migrations, and existing authority records can be linked from creators by identifier,
  database id or unique exact name.
- Development demo data: `python manage.py seed_catalogue_taxonomy` (or
  `seed_demo_catalogue`) creates/updates reference data only when `DEBUG` is true and
  `ILMDAS_ENVIRONMENT` is not `production`; the offline sample catalogue's first e-book
  carries representative public e-book metadata for UI development and tests.

### Verification snapshot

- Backend: `ruff check`, `ruff format --check`, `mypy apps config`,
  `makemigrations --check --dry-run`, and
  `pytest apps/ --cov=apps --cov-report=term --cov-fail-under=80` — 918 passed,
  3 skipped, 1 deselected, coverage 89.03%.
- Live ClamAV in the development Compose stack: the pinned `clamav` service was
  healthy with current signatures, and `scan_object` against `clamav:3310`
  returned `clean` for a safe PDF/stream and `infected` for EICAR. The stack health
  endpoint returned `ok`.
- Frontend: `npm run lint`, `npm run type-check`, `npm run format:check`,
  `npm run test:coverage` (59 suites / 352 tests), `npm run build` and
  `npm run test:e2e` (13 tests).
- Security gates: `detect-secrets scan --baseline .secrets.baseline`,
  `pip-audit -r backend/requirements/base.txt` and
  `npm audit --audit-level=high --omit=dev` report no newly detected secrets or known
  vulnerabilities.
