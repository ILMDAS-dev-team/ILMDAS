# ILMDAS local setup

This is the developer setup for a Windows machine. The same Docker and npm commands
work in bash / WSL / macOS.

The business baseline (BRS) and the SRS fix the stack: Next.js, Django, PostgreSQL,
Elasticsearch, S3-compatible storage, and IIIF/Cantaloupe. Flutter is not part of
this setup. Deployment to the OSTA data center is not part of this setup.

**How local runtime is split (same idea as OUPDMS):**

1. **Backend stack runs in Docker.** Django, PostgreSQL, Elasticsearch, MinIO and
   ClamAV start with `docker compose -f docker-compose.dev.yml up -d --build`. You do
   not need a host Python install for day-to-day API work.
2. **Frontend runs natively.** Next.js uses `npm run dev` for fast hot reload.

ILMDAS does **not** run Celery, Redis, Nginx, or PostGIS locally. Those are either
out of scope or reserved for later deploy work.

Prove a fresh machine end-to-end with
[ILMDAS_Setup_Verification_Guide.md](ILMDAS_Setup_Verification_Guide.md).
Team CI workflow is in [ILMDAS_Team_CI-CD.md](ILMDAS_Team_CI-CD.md).

## Install the tools

1. Install Git and confirm `git --version`.
2. Install Node.js 20 and confirm `node --version` and `npm --version`.
3. Install Docker Desktop, start it, and confirm `docker compose version`.

You do **not** need a local PostgreSQL, Elasticsearch, MinIO, or Python install for
the default path. Docker provides the API and infra. (CI and optional host tooling
may still use Python.)

## Get the code

```powershell
git clone <repository-url> ilmdas
cd ilmdas
```

If you already have the folder, open a terminal in `ilmdas`.

## Start the backend stack

```powershell
docker compose -f docker-compose.dev.yml up -d --build
docker compose -f docker-compose.dev.yml ps
```

Or: `make up`.

Wait until `backend`, `postgres`, `elasticsearch`, `minio`, and `clamav` are running.
`minio-init` creates the private bucket `ilmdas-files` and then exits.
Elasticsearch can take a minute the first time; ClamAV can take longer on first
download of its signature database.

Confirm search from the host:

```powershell
curl http://localhost:9200
```

You should see a JSON body with a cluster name. If the connection is refused, Docker
is not running or port 9200 is already taken.

The API stores a checksum and an `s3://` reference. It does not store the file in
PostgreSQL, and it does not return a public URL. Optional: open the object-storage
console at http://localhost:9011 (user `ilmdas` / password `ilmdas-local-only`) to
inspect the bucket. Leave anonymous access off.

Compose already injects backend environment (Postgres/ES/MinIO/ClamAV service
hostnames). You do **not** need `backend/.env` for the Docker path. `backend/.env.example`
remains names-only for documentation and optional host runs.

### Uploads and ClamAV

- The backend scans every upload (digital objects, storage uploads, cover images and
  membership documents) with ClamAV over `clamd`'s INSTREAM protocol. Development
  Compose sets `AV_SCANNER_HOST=clamav`, `AV_SCANNER_PORT=3310`, and
  `AV_SCANNER_TIMEOUT=120`; a host socket can instead be configured with
  `AV_SCANNER_SOCKET`. All four names are listed in `backend/.env.example`.
- An infected file is refused before it reaches object storage. For a digital object,
  a clean scan stores `scan_status=clean` and unlocks publishing. If ClamAV is not
  configured, still starting, unreachable, times out, or returns an unexpected reply,
  the object stays `pending` / "Not yet scanned" and publishing answers `400` with
  code `scan_not_clean` (never claiming protection).
- `clamav` has a health check in Compose. Wait for it to become healthy after first
  start. A file uploaded while the scanner was down can be rescanned by an archivist
  with `POST /api/v1/archive/objects/<id>/rescan/` once `clamav` is available.
- The EICAR test file is rejected locally as an extra check; it is not a substitute
  for real signatures. Production deployments must configure a reachable `clamd`
  with up-to-date signatures and a stream limit at least as large as the largest
  allowed upload.

## Migrate and check the API

```powershell
docker compose -f docker-compose.dev.yml exec backend python manage.py migrate
curl http://localhost:8010/api/v1/health/
```

Or: `make migrate`.

- `"status": "ok"` means the database, Elasticsearch, and the bucket all answered.
- `"status": "failed"` with HTTP 503 means a check is `not configured` or
  `unreachable`. Start the matching container or re-run compose so
  `minio-init` can create the bucket.

Create a Django admin user only when you need the admin site:

```powershell
docker compose -f docker-compose.dev.yml exec backend python manage.py createsuperuser
```

Or: `make superuser`. The admin site is http://localhost:8010/admin/. It is not
linked from the public website.

## Web application

```powershell
cd frontend
npm ci
npm run dev
```

Open http://localhost:3010/ and http://localhost:3010/staff. Narrow the browser to
360px. The navigation wraps and the page stays inside the viewport. The public header
does not contain Administration or a staff link.

The staff IIIF page is http://localhost:3010/staff/status. With an empty
`IIIF_ENDPOINT` it must not claim that viewing succeeded.

`frontend/.env` is optional. Set `NEXT_PUBLIC_API_URL=http://localhost:8010` if the
API is not on that address. The client sends `X-Correlation-ID` on every request.

### Demo catalogue

The public catalogue (http://localhost:3010/catalogue) reads the API. To fill it with
30 demo records across every tab, language and access level:

```powershell
docker compose -f docker-compose.dev.yml exec backend python manage.py seed_demo_catalogue --with-accounts
```

- It runs only with `DEBUG` on, and is safe to run again. `--reset` deletes the
  `DEMO-*` records first; other records are never touched.
- `--with-accounts` adds three demo plans (`demo-history`, `demo-lit-sci`,
  `demo-research`) and three users, all with the password `Demo@ILMDAS-2026` (change it
  with `--password`):
  - `demo_librarian`: catalogue staff.
  - `demo_archivist`: Digital Archivist. Uploads files (use this account in a live demo).
  - `demo_member`: an active History plan. History books open; Science stays locked.
  - `demo_reader`: signed in, no plan. Locked books list the plans that open them.
- Two demo records must never appear publicly: a staff-only record and a draft.
- Most demo e-books get a small generated PDF and many get a cover, stored in MinIO
  like a staff upload (http://localhost:9011, under `catalogue/`). E-books `DEMO-0008`
  and `DEMO-0014` stay without a file, to show "Digital copy coming soon". Without
  MinIO, run with `--no-files`.
- Printed demo books get physical copies (call number, shelf, status); the item page
  lists them.
- Staff add a description and a cover (JPEG, PNG or WebP, up to 2 MB) on the staff
  resource form. Files (PDF, EPUB, video, audio, images) are **digital objects** in the
  Archive, listed under "Digital files" on the same form. Readers open them at
  `/catalogue/<id>/read` (PDF) or through `/api/v1/catalogue/items/<id>/media/<object>/`,
  which supports byte ranges so players can seek. The API checks access on every request
  and records `catalogue.item.opened` once per open.

#### Who does what with files and copies

A catalogue record has zero or more digital objects and zero or more physical copies
(SRS §7.1, ILMDAS-40).

| Task | Roles |
|---|---|
| Create, edit, publish a record and its cover | Librarian, Digital Archivist, System Administrator |
| Register a digital object and upload its file | Digital Archivist, System Administrator (ILMDAS-56) |
| See a record's digital files | Librarian, Digital Archivist, System Administrator |
| Add a physical copy (barcode, call number, shelf) | Librarian, System Administrator (Django admin for now) |
| Open or stream a file | Decided per request from the access level and the reader's plan (ILMDAS-61) |

Upload limits per kind, overridable in the environment: `ARCHIVE_MAX_BYTES_DOCUMENT`
(100 MB), `ARCHIVE_MAX_BYTES_IMAGE` (200 MB), `ARCHIVE_MAX_BYTES_AUDIO` (300 MB),
`ARCHIVE_MAX_BYTES_VIDEO` (1 GB). In production the reverse proxy's request body limit
must allow the largest one. The backend now needs `mutagen` (read audio and video
length): rebuild the image after pulling (`docker compose -f docker-compose.dev.yml
build backend`).

#### Real demo content (open-licence media)

`--media` attaches real, openly licensed files to the demo records, so a client can read,
watch and listen during a presentation:

```powershell
docker compose -f docker-compose.dev.yml exec backend python manage.py seed_demo_catalogue --with-accounts --media
```

| Record | Files | Licence |
|---|---|---|
| `DEMO-0003` A History of Ethiopia, Nubia and Abyssinia (Budge) | PDF book | Public domain |
| `DEMO-0006` Mallattoolee COVID-19 (Afaan Oromoo leaflet) | PDF | Public domain |
| `DEMO-0012` A Grammar of the Galla Language (Tutschek, 1845) | PDF book | Public domain |
| `DEMO-0020` Buna Qalaa: Traditional Coffee Roasting | Video, 30 s | CC BY-SA 4.0 |
| `DEMO-0021` Oromo Talk Show with Habtamu Lamu (members) | Video, 3 min | CC BY 3.0 |
| `DEMO-0023` Historical National Anthems of Ethiopia | 2 recordings | Public domain |
| `DEMO-0025` Speeches of Emperor Haile Selassie I (members) | 2 recordings | Public domain |
| `DEMO-0027` Map of Abyssinia and the Source of the Nile (1790) | Map scan | Public domain |
| `DEMO-0028` Haile Selassie in His Study, Addis Ababa (c. 1942) | Photograph | Public domain |
| `DEMO-0029` Four Gospels in Ge'ez (13th century) | 2 page images | CC BY-SA 4.0 |

- The list, with each file's source page, author and checksum, is in
  `backend/apps/catalogue/demo_media/manifest.json`. All files come from Wikimedia
  Commons; the item page shows each file's licence and source.
- The first run downloads about 90 MB into `backend/.demo-media/` (not committed) and
  checks each file against the checksum Commons publishes. Later runs reuse it and add
  nothing new. Wikimedia limits download speed: the command pauses between files and
  retries when asked to wait, so the first run can take a few minutes. A file that still
  fails is skipped with a warning; run the command again later to fetch it.
- Without a network connection the records still load, with their generated PDFs.

#### Uploading IQQO's own files

Only a **Digital Archivist** or **System Administrator** may add files (ILMDAS-56).

- **Live, in the browser:** sign in as `demo_archivist`, open **Staff → Catalogue**, edit
  a record, and under **Digital files** choose the file type, pick a file from the computer
  and watch the upload progress. The server checks the real type, size and SHA-256. Once
  the record is published the file opens on the public item page straight away.
- **Before the demo, from a folder:** put the files and a `files.csv` in a folder inside
  the backend directory (for example `backend/iqqo-media/`, which the container sees as
  `/app/iqqo-media/`), then run:

  ```powershell
  docker compose -f docker-compose.dev.yml exec backend python manage.py import_media /app/iqqo-media
  ```

  `files.csv` has one row per file. Only `file`, `title` and `kind` are required:

  ```csv
  file,title,kind,creator,type,year,language,category,access_level,label,description,rights_statement,attribution
  gadaa.mp4,Gadaa Lecture,video,IQQO,video,2024,om,history,member,,A lecture on the Gadaa system,© IQQO,
  songs-a.mp3,Weedduu Oromoo,audio,IQQO,audio,2023,om,literature,public,Side A,,© IQQO,
  ```

  `kind` is `pdf`, `epub`, `image`, `audio` or `video`. A row joins the record with the
  same `identifier`, or else the same title; otherwise a record is created and
  published. Running it again skips files a record already has. A bad row is reported
  and the rest still load. Keep IQQO's files out of git.

To show the catalogue without a backend, start the frontend with
`NEXT_PUBLIC_CATALOGUE_SOURCE=sample`. It then reads built-in sample data and shows a
"Demo data" label.

Password-reset delivery has two supported modes. Choose one.

### Option 1: Mailpit (local development)

The compose stack runs Mailpit and captures every message locally. No credentials
or internet access are needed. Start the stack and open http://localhost:8025 to
read the captured messages.

Compose defaults:

```dotenv
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=mailpit
EMAIL_PORT=1025
EMAIL_USE_TLS=false
EMAIL_USE_SSL=false
DEFAULT_FROM_EMAIL=noreply@ilmdas.local
```

Mailpit does not deliver mail, so use it to inspect the reset link and message
content. Remove any old Gmail SMTP overrides from your local `.env`; the compose
defaults now point at Mailpit. Do not point a phone or another device at
`localhost:3010` unless the frontend is reachable from that device.

### Option 2: Brevo transactional API (staging and production)

ILMDAS sends through `django-anymail` over Brevo's HTTPS API, so it works on
networks that block SMTP ports. Brevo is a configuration change rather than a code
change. Brevo also provides SMS, but Anymail covers email only; SMS still needs its
own integration.

```dotenv
NOTIFICATION_EMAIL_PROVIDER=apps.notifications.providers.EmailBackendProvider
EMAIL_BACKEND=anymail.backends.brevo.EmailBackend
BREVO_API_KEY=your-brevo-api-key
DEFAULT_FROM_EMAIL=no-reply@your-verified-domain.example
```

`DEFAULT_FROM_EMAIL` must use a domain or address you control and have verified in
Brevo. `noreply@ilmdas.local` is only for Mailpit and must not be used in staging or
production.

Before going live:

1. Verify the sending domain in Brevo and publish SPF, DKIM, and DMARC records.
2. Confirm Brevo delivers to Ethiopian addresses and check SMS sender-ID rules
   separately if SMS is added.
3. Review the data-processing terms: member names, contacts, and loan details leave
   the system.
4. Estimate monthly volume from loans, due-date reminders, and overdue notices
   before choosing a plan.
5. Have an IQQO subject-matter expert review the Afaan Oromoo and Amharic reset
   copy. The tests prove every string exists; they do not prove the wording is
   correct.

Then restart the backend:

```powershell
docker compose -f docker-compose.dev.yml up -d --force-recreate backend
```

Send a delivery test before relying on reset email:

```powershell
docker compose -f docker-compose.dev.yml exec backend python manage.py send_test_email --to you@example.org
```

With Mailpit, the command records `sent` and the message appears at
http://localhost:8025. With Brevo, the command succeeds only when the provider
reports `sent`. It prints only the delivery record id, not the recipient address.
Each run sends one message and records one delivery attempt, so it is not
idempotent. Real Brevo delivery is proven only by sending from staging and
checking the inbox and Brevo dashboard.

Delivery-status webhooks are not implemented. If they are added later, verify
Brevo's webhook signature before any state change, and keep the payload out of logs.

### Reset links

`FRONTEND_BASE_URL` is the address written into the email link. Keep
`http://localhost:3010` only when you open the link on the same machine. If you open
the email on a phone, use a LAN or deployed URL that the phone can reach.

The raw token appears only in that link and in memory. It is stored as a SHA-256
digest and is never written to logs or notification records. Notification failures
log only the template, record id, and failure class.

The reset page removes the token from the address bar after it loads and serves
`Referrer-Policy: no-referrer`, so the link is not sent to third-party sites.

Production sends reset email in a worker thread, so a known address does not take
measurably longer than an unknown one. Local development and tests stay synchronous
for predictable output.

### Account-existence disclosure

`PASSWORD_RESET_REVEAL_ACCOUNT_EXISTS` is `false` in `.env.example`, in Compose, and
in base settings. Only the development settings module reads the variable, so
production and test cannot enable it even when it is set. It enables account
enumeration, so turn it on only in a local `.env` while testing the reset form:

```dotenv
PASSWORD_RESET_REVEAL_ACCOUNT_EXISTS=true
```

The API then returns `account_exists` and `delivery`, and the form shows whether
the address matched an active account and whether email delivery succeeded.

### Notification coverage

FR-CIR-011 requires both email and SMS due-date reminders. Email delivery is
implemented; SMS is not. Anymail does not cover Brevo SMS, so SMS needs its own work
item, including an Ethiopian sender-ID and delivery check before it can be planned.

WhatsApp delivery is not enabled. It requires a WhatsApp Business / Twilio/Meta API
account, a verified sender, and a phone number stored on the user.

## Daily routine

1. `docker compose -f docker-compose.dev.yml up -d --build` (or `make up`)
2. In another terminal: `cd frontend` → `npm run dev`
3. Before a PR, run the quality commands below (or the matching `make` targets)

## Checks before a change

Install git hooks once (needs a local Python with `pre-commit`, or use the backend
container’s environment if you prefer):

```powershell
docker compose -f docker-compose.dev.yml exec backend pip show pre-commit
docker compose -f docker-compose.dev.yml exec backend pre-commit install
```

If `pre-commit install` from the container cannot write your host `.git/hooks`,
install `pre-commit` once on the host and run `pre-commit install` from the repo root.

Hooks run Ruff, ESLint, Prettier, secret scanning, and file hygiene. They do **not**
run mypy, pytest, or `tsc`.

Backend (in Docker):

```powershell
docker compose -f docker-compose.dev.yml exec backend ruff check .
docker compose -f docker-compose.dev.yml exec backend ruff format --check .
docker compose -f docker-compose.dev.yml exec backend mypy apps config
docker compose -f docker-compose.dev.yml exec backend python -m pytest apps/ --cov=apps --cov-fail-under=80 -v
```

Or: `make backend-lint` and `make backend-test`.

Frontend, from `frontend`:

```powershell
npm run lint
npm run type-check
npm run format:check
npm run test:coverage
npm run build
npm run test:e2e
```

Or one line (same gates): `make frontend-check`
Or from `frontend`: `npm run check`

Local smoke (compose must be up; CI jobs exist but are **Skipped** via `if: false`):

```powershell
make backend-smoke
make frontend-e2e
```

`make backend-smoke` GETs `http://localhost:8010/api/v1/health/` and expects
`"status": "ok"`. Override the base URL with `SMOKE_BASE_URL` if needed.

Pytest uses SQLite inside the container for unit tests, so it does not need live
Postgres for those cases. `migrate` against the compose database is the check that
the same migrations apply to PostgreSQL. Smoke is excluded from default pytest
via `-m "not smoke"`.

CI uploads coverage to Codecov (patch target 90%) when `CODECOV_TOKEN` is set.
Without the secret, upload is skipped; the coverage gates still apply.

## Stop

```powershell
docker compose -f docker-compose.dev.yml down
```

Or: `make down`. Add `-v` only when you intend to delete the local database, index,
and bucket data.

## Optional: run the API on the host

Only if you prefer a host venv instead of the backend container. Install Python
3.12+, copy `backend/.env.example` to `backend/.env`, and use **localhost** URLs
(Postgres on host port **5433**, object storage on **9010**). Keep compose running for
infra only, or stop the `backend` service. This path is optional; the default team
path is Docker.

## Troubleshooting

| What you see | What to do |
|---|---|
| Backend container restarting | `docker compose -f docker-compose.dev.yml logs backend` |
| Sign-in or saving fails with a CSRF error, or `curl http://localhost:8010/api/v1/health/` gives "Empty reply from server" (often after a PC restart) | The backend has stopped answering. Recreate it: `docker compose -f docker-compose.dev.yml up -d --force-recreate backend`. If the browser still shows 403, clear the cookies for `localhost`. The backend now waits for the database at start (`wait_for_db`), which prevents most cases |
| Health says the database is unreachable | Wait for postgres healthy; confirm migrate ran |
| Health says object storage is unreachable | Confirm `minio` is Up; check `minio-init` exited 0 |
| Port 5433, 8010, 9010, or 9200 is in use | Stop the other process or change the host port in compose |
| Coverage below 80% | Read the missing-lines report; add tests before changing omit rules |
| Codecov upload skipped in CI | Optional until `CODECOV_TOKEN` is set |
| `next build` fails | Run `npm run build` locally and fix the reported errors |
| `npm ci` cannot find the lockfile | Run `npm install` once from `frontend` |
| Public page shows an administration link | That is a defect. The public layout must not link to `/staff` or Administration |
