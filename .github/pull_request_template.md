## Summary

Hardens the platform review findings and extends the catalogue end to end: staff guards validate backend sessions, uploads are server-keyed with conditional writes, malware scanning uses a real ClamAV `clamd` engine with truthful status and a publishing gate, and cross-origin/staging cookie and CORS settings are configurable. Adds audited configurable resource types and categories, an extended physical/digital resource and journal/report model, circulation eligibility plus plan subject-grant checks for digital delivery, and dynamic staff/public catalogue UI with tests. Also adds the first-version e-book metadata model: required-at-registration fields, optional metadata added later, authority-linked creators, system-generated file metadata, public display and acquisition/scope access rules.

Suggested PR title: `feat(catalogue): security hardening, configurable taxonomy and e-book metadata`

## Work Item

Review findings Tasks A–E plus the first-version e-book metadata model (no linked tracker issue number supplied).

## Bounded Context

<!-- Tick every context this PR touches. -->

**Backend (Django)**
- [x] `core`: API platform, middleware, error format, storage, search, IIIF
- [x] `accounts`: users, roles, sign-in
- [x] `catalogue`: bibliographic records, search
- [x] `circulation`: loans, renewals, reservations, fines
- [x] `archive`: digitised objects, OCR, fixity
- [ ] `publishing`: journals and open access
- [ ] `payments`: payment providers, callbacks, reconciliation
- [ ] `audit`: audit trail

**Frontend (Next.js)**
- [x] `(public)`: home, OPAC, about
- [x] `(staff)`: staff workspaces

**Platform**
- [ ] Docker, Compose or infrastructure
- [x] CI workflow or developer tooling

## Type of Change

<!-- Select one. The type sets the commit prefix in the title. -->

- [x] `feat`: New functionality
- [ ] `fix`: Bug fix
- [ ] `docs`: Documentation only
- [ ] `refactor`: Internal code improvement, no behaviour change
- [ ] `test`: Tests only
- [ ] `chore`: Tooling or dependency change
- [ ] `build`: Build system or packaging change
- [ ] `ci`: Pipeline change

## Backend Checklist

- [x] Models changed: migration created with `makemigrations`, and reviewed
- [x] Migration is reversible, or the reason it is not is written in Deployment Notes
- [x] Serializers validate input and return only the fields the API documents
- [x] Views and services keep business logic out of request handling
- [x] New or changed endpoints are reflected in `docs/` or the API reference
- [x] Settings changes are in the correct file (`base`, `development`, `test`, or `production`)
- [x] Management commands are idempotent and log what they change
- [x] Type hints added, and `mypy apps config` passes
- [x] Ruff lint and format pass locally
- [ ] Not applicable to this PR

## Frontend Checklist

- [x] Components are typed, and `npm run type-check` passes
- [x] New strings are in all three language catalogues (Afaan Oromoo, English, Amharic)
- [x] Layout checked at mobile and desktop widths
- [ ] Not applicable to this PR

## Security

- [x] No secrets, tokens or credentials in code, tests, fixtures or Docker files
- [x] New environment variables are listed in `backend/.env.example` (names only)
- [x] New dependencies are pinned and have been checked for known vulnerabilities
- [ ] Not applicable to this PR

## Documentation & CI

- [x] Documentation updated where behaviour, setup or configuration changed
- [x] `README.md` or a file in `docs/` reflects new commands or steps
- [ ] CI workflow still passes on this branch: `backend-lint`, `backend-tests`, `frontend-lint`, `frontend-tests`, `frontend-e2e`
- [ ] New CI steps or tools documented in `docs/ILMDAS_Team_CI-CD.md`
- [ ] Not applicable to this PR

## Testing Notes

<!-- Describe how you tested. Paste the command you ran and its result. -->

- [x] `make backend-test` passes, with coverage at or above 80%
- [x] `make frontend-test` passes
- [x] `make migrate` succeeds on a clean database
- [x] New tests cover the main path and at least one failure path
- [x] Manual check done locally (describe the steps below)

**How I tested:**

`make` is not installed in this environment and the local Docker Compose stack was not started, so the same underlying commands were run directly. Results:

- Backend: `ruff check apps config`, `ruff format --check apps config`, `mypy apps config`, `manage.py makemigrations --check --dry-run` passed. Full suite with `DJANGO_SETTINGS_MODULE=config.settings.test python -m pytest apps/ --cov=apps --cov-report=term --cov-fail-under=80` passed: **792 passed, 3 skipped, 1 deselected, coverage 88.82%**.
- Live ClamAV check in the Compose stack: `ilmdas-clamav-1` healthy with the pinned `clamav/clamav:1.5.5-debian13-slim` image and current signatures; `scan_object` against `clamav:3310` returned `clean` for a safe PDF and streamed `BytesIO`, and `infected` for the EICAR test file. Health endpoint returned `{"status":"ok"}` with database, Elasticsearch, object storage and ClamAV service running.
- Migrations: fresh SQLite database `migrate` succeeded; unapplying the new `catalogue 0009` and `archive 0005` (`migrate catalogue 0008`, `migrate archive 0004`) succeeded; forward `migrate` succeeded again. Earlier reversibility checks for `circulation 0003`, `archive 0003` and `catalogue 0006` also passed. The running dev stack was migrated to `archive 0005` and `catalogue 0009`.
- Frontend: `npm run lint`, `npm run type-check`, `npm run format:check`, `npm run test:coverage` (**57 suites / 336 tests passed**), `npm run build`, `npm run test:e2e` (**13 passed**) passed.
- Security gates: `detect-secrets scan --baseline .secrets.baseline` (clean), `pip-audit -r backend/requirements/base.txt` (no vulnerabilities), `npm audit --audit-level=high --omit=dev` (0 vulnerabilities).
- Manual browser check in Playwright Chromium against the local Django development server, the real API-backed Next.js app, and the sample catalogue adapter:
  - Signed in as `demo_librarian`, selected the E-book resource type, and verified the required registration panel plus Identifiers, Summary/contents, Licence/circulation/permissions and Accessibility sections appear with carrier `online_resource`, file format `epub` and access scope `public`. Changing access scope to `staff_only` switched the access level to Staff only.
  - Opened an existing e-book for editing and confirmed read-only system-generated file metadata (file name/MIME, size, SHA-256, pages, reflowable, scan status, OCR status, full-text index and read-only storage object key). This check found a long storage key overflowing the 375px layout; wrapping was fixed in `catalogue-status-list` and rechecked at 375×812.
  - Checked the public sample e-book detail (`/catalogue/1`): subtitle, summary, table of contents, publisher, acquisition model, access scope, edition, e-ISBN, DOI, OCLC, DDC, LC call number, LCSH/MeSH, licence and Creative Commons link, screen-reader/alt-text/tagged-PDF and WCAG level render, with no storage key, vendor contract or other private metadata.
  - Checked the staff form, existing e-book edit view and public detail at 1440×900 and 375×812: `documentElement.scrollWidth` and `body.scrollWidth` matched the viewport width (no page-level horizontal overflow).

## Screenshots

Not committed. The manual browser captures were written to `/tmp/opencode/` (`staff_ebook_1440.png`, `staff_ebook_375.png`, `staff_ebook_edit_1440.png`, `staff_ebook_edit_375.png`, `public_ebook_detail_1440.png`, `public_ebook_detail_375.png`) and are not part of the repository.

## Deployment Notes

- [ ] No deployment step needed
- [x] Steps needed after merge (migrations, configuration, index rebuild):

<!-- For example: run migrate, rebuild the catalogue index, set a new variable. -->

1. Run `python manage.py migrate` for `catalogue/0007`, `catalogue/0008`, `catalogue/0009`, `archive/0004`, `archive/0005` and `circulation/0004`.
2. Create/configure production resource types and categories through the staff/admin API. The taxonomy migration intentionally seeds nothing; do not run the development-only `seed_catalogue_taxonomy` in production. Authority records are referenced by creators but are not seeded by migrations; import/load existing authority data and link creators by identifier, database id or unique exact name.
3. Set cross-origin deployment settings as needed: `NEXT_PUBLIC_API_URL` / `INTERNAL_API_URL`, `CORS_ALLOWED_ORIGINS`, and for staging/production cross-site cookies `SESSION_COOKIE_SAMESITE=None`, `CSRF_COOKIE_SAMESITE=None`, `SESSION_COOKIE_SECURE=true`, `CSRF_COOKIE_SECURE=true` (plus optional cookie domains).
4. Rebuild/reindex the catalogue search index because the indexed public document fields changed and now include approved public e-book metadata.
5. Deploy a reachable ClamAV `clamd` with current signatures and a stream size limit at least as large as the largest archive upload; configure `AV_SCANNER_HOST`/`AV_SCANNER_PORT` or `AV_SCANNER_SOCKET` and `AV_SCANNER_TIMEOUT`. Development Compose includes the pinned `clamav/clamav:1.5.5-debian13-slim` service. If the engine is unreachable, uploads stay `pending` and publishing is blocked until an archivist rescans clean.

## Reviewer Notes

- Focus first on the security boundaries: backend-validated staff session in `frontend/src/lib/auth.ts` / `middleware.ts`, archive reference masking, server-generated upload keys with conditional writes and rollback, scanner pending/infected states and publishing gate, and cross-origin/staging cookie settings.
- Taxonomy decisions: `ResourceType` and `ResourceCategory` use immutable codes and retire rather than delete; every create/edit/retire writes an audit record; legacy string fields are kept in sync through compatibility adapters so existing records/tests remain valid; legacy fallback applies only when configured tables are empty (or offline sample mode).
- Access decisions: circulation still uses one FR-MEM-004 eligibility check over `PhysicalItem`; digital delivery checks `DigitalObject.access_level` and plan subject grants server-side with `resource.subject_codes`. E-book acquisition/scope rules combine with the access level: open access opens public scope, subscription needs an active plan, registered-members scope needs sign-in, and on-campus/staff scopes stay restricted; scope and level are kept in sync in the staff form.
- E-book metadata decisions: required registration validation applies to newly created e-books (legacy blank e-books remain editable; updates validate supplied fields and reject clearing nonblank required values). Creators link to `AuthorityRecord` by identifier/id or unique exact name. `ResourceType.allowed_formats` uses digital-object format codes (`pdf`, `epub`, `image`, `audio`, `video`); PDF/A is an e-book `file_format` value (`pdf_a`) uploaded under the `pdf` kind. System file metadata is derived from the primary stored `DigitalObject` and shown read-only. Public serializers and search documents expose only approved public e-book fields; vendor URL, contract id, storage keys, object references and user metadata never leave staff endpoints.
- Security tests cover the ClamAV INSTREAM protocol with local fake `clamd` servers (TCP and Unix socket) for clean, found, malformed, empty and oversized replies, plus fail-closed behavior when unconfigured or unreachable.
- The malware scanner is a real ClamAV `clamd` client with truthful status and fail-closed pending behavior when the engine is unavailable; local Compose includes a pinned ClamAV service, and production must configure/monitor `clamd` with current signatures.
- GitHub Actions has not run on this uncommitted branch; all local equivalent gates passed. No new CI steps/tools were added.

## Pre-merge Checklist

- [x] Title follows `type(scope): summary`, for example `feat(catalogue): add language filter to OPAC search`
- [x] Scope is one of the bounded contexts above, or `web`, `infra`, `ci`
- [x] Self-review done, with no debug output, commented-out code or unexplained TODOs
- [ ] Branch is up to date with the target branch
- [ ] All CI checks are green
