# Jishnu Health Centre

Premium multipage clinic website and appointment request dashboard for Jishnu Health Centre – Jishnu Clinic, Perungudi, Chennai. Developed by Spironova AI LLP.

## Run the demo

Use Python 3.11 or newer. The default configuration starts in demo mode with SQLite, search indexing disabled, and database-backed live appointment intake disabled.

```sh
python -m venv .venv
```

Activate the environment for your shell.

```sh
# macOS or Linux
source .venv/bin/activate
# Windows PowerShell
.venv\Scripts\Activate.ps1
# Windows Command Prompt
.venv\Scripts\activate.bat
```

```sh
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000. Development applies Alembic migrations at startup. For persistent local signing across reloads, copy `.env.example` to `.env` and set a random `SECRET_KEY` generated with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. The standalone migration command is `alembic upgrade head`.

## WhatsApp consultation requests

The public **Request Appointment** link opens the consultation form at `/appointment`. Select a date and, optionally, a time in 15-minute increments throughout the day (IST). The clinic confirms the visit time. The browser keeps separate form sessions. The form sends a POST to validate the details and then opens a WhatsApp draft. The visitor reviews it and taps **Send** before the clinic receives anything. The website does not retain those details in the appointment database or browser session. Diagnostic service links continue to use the original online form.

Set the recipient and time interval under `consultation_booking` in `app/data/clinic.json`. The `availability` setting controls the advertised clinic opening hours. Restart the application after editing that file. To turn off consultation handoff, set `WHATSAPP_CONSULTATIONS_ENABLED=false`. See the [WhatsApp Click to Chat guide](https://faq.whatsapp.com/5913398998672934/).

## Demonstrate appointments and administration

1. Open `/appointment/online`, select a service and preferred date, and submit with the preset demonstration contact details. Copy the request reference from the receipt.
2. Create a local demonstration administrator. The command prompts privately for a unique password.

   ```sh
   python -m scripts.create_admin --username demo-staff
   ```

3. Open [Staff sign in](http://127.0.0.1:8000/admin/login), find the new row by reference, and demonstrate editing details or changing status.
4. Use `--reset` with an existing username to rotate the password and expire its sessions.

Demo submissions use server-provided synthetic identity values even if a browser sends different values. They are excluded from the live dashboard and send no notifications. Set up a different administrator and database for production.

## Project structure

```text
.
├── app/
│   ├── config.py, content.py, database.py, main.py, presentation.py
│   ├── core/security.py
│   ├── data/                    Clinic, service and FAQ copy
│   ├── models/                  Appointment, administrator, session and rate-limit tables
│   ├── routers/                 Pages, services, appointment intake and staff dashboard
│   ├── schemas/                 Pydantic validation
│   ├── services/                Persistence and optional SMTP notification
│   ├── static/
│   │   ├── css/, js/           Responsive design and progressive motion
│   │   ├── fonts/, icons/, vendor/
│   │   └── images/             Clinic, hero, services and branding
│   └── templates/              Public pages, components, admin and error views
├── migrations/                 Alembic environment and version history
├── scripts/                    Asset build, administrator creation and retention job
├── tests/                      Request, database and Chrome browser tests
├── ASSET_SOURCES.md
├── .env.example, .gitignore, .dockerignore, alembic.ini
├── Dockerfile, requirements.txt, requirements-dev.txt
└── README.md
```

After changing CSS or JavaScript, run `python -m scripts.build_assets` with Node.js installed. The minified bundles are included for serving and cloud builds.

## Data and integrations

- Edit `app/data/clinic.json` for the clinic and doctor information, address, phone, public hours, ratings, map links, portrait path, logo assets and development credit. Set the hours only after clinic confirmation. An address-based Maps search is the default. Restart the app after changing the clinic data.
- The portrait path is relative to `app/static/`. Update the path and dimensions in the clinic configuration when replacing the photo. Leaving the path empty shows the doctor's initials.
- Configure a verified Google profile and map in the same file. Set `rating.verified` only after verifying the score and count. The production page otherwise hides the rating. Ratings are omitted from structured data.
- Public JSON endpoints are `GET /health`, `GET /api/services`, and `POST /api/appointments`. For a JSON submission, first retrieve `GET /appointment` in the same session, carry its cookie and send the form CSRF token as `X-CSRF-Token`. Fields are `full_name`, `phone`, optional `email`, `service` (slug), `preferred_date` (ISO date), `preferred_session` (`morning`, `evening`, or `any`), and `consent` (boolean). The native browser form also supports submission without JavaScript.
- The collection uses clinician-confirmed scheduling outside this site. Updating a dashboard status does not contact a patient. Clinic staff confirm visits using their approved workflow.
- Optional email uses authenticated SMTP with STARTTLS or implicit TLS. Set host, port, credentials when required, sender and recipient. The message only directs staff to the dashboard. Check delivery with a staging SMTP account before enabling it. The consultation form opens a WhatsApp draft for the visitor to send.

## Test

```sh
pip install -r requirements-dev.txt
python -m playwright install chromium
python -m pytest
```

Browser tests start a separate local server with synthetic data. If Google Chrome is installed, set `JISHNU_BROWSER_CHANNEL=chrome` to use it instead of the Playwright browser. To run the normal database tests against an isolated PostgreSQL test database, set `JISHNU_TEST_DATABASE_URL` for a dedicated empty database. The tests create and remove their own isolated schemas. Use a disposable database created for testing.

## Verification

The automated suite passed on PostgreSQL with Chrome (48 tests) and on SQLite with Chrome (47 tests and one PostgreSQL-only check skipped). Chrome exercised the homepage from 320px to 2560px, the public link and image inventory, gallery and menu controls, end-to-end appointment and dashboard flows, and isolated WhatsApp consultation drafts. Axe reported no WCAG A or AA violations on the sampled public pages, staff sign-in and gallery dialog. These automated checks are not a full WCAG conformance audit.

Local mobile Lighthouse scores for the demo homepage were 100 performance, 100 accessibility and 100 best practices, with a 1.8-second largest contentful paint in the redesigned homepage audit. SEO scored 69 with the demo's noindex directives and 100 in a separate local indexable configuration. These are lab measurements. The Docker build and delivery through a live SMTP provider were not exercised.

## Deploy the public site to Cloudflare Workers Free

The Cloudflare build renders the existing page templates and serves the public pages, images and fonts as static assets. A Worker handles the WhatsApp consultation form with a separate browser session, date and time validation, and a prefilled message to the clinic. Diagnostic requests direct visitors to call the clinic. The database-backed staff dashboard and online intake run on the FastAPI host described below. [Cloudflare Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/).

### Preview locally

Activate the project’s Python virtual environment before running these commands.

```sh
python -m pip install -r requirements-cloudflare.txt
npm ci
npm run build:cloudflare
npm run dev:cloudflare
```

Open [the local Cloudflare preview](http://127.0.0.1:8787/). Run the build command again after editing templates or clinic data. To check the deployment bundle without uploading it, run `npm run deploy:cloudflare -- --dry-run`.

### Connect GitHub

1. Push the project source to your GitHub repository. The ignore rules exclude local database files, environment secrets, build output and the original PNGs at the project root. The website uses the prepared assets under `app/static/`.
2. In Cloudflare **Workers & Pages**, create a Worker by importing the GitHub repository and choose the production branch, usually `main`. Keep the root directory set to the repository root and use the Worker name `jishnu-health-centre` from `wrangler.jsonc`. [Workers GitHub integration](https://developers.cloudflare.com/workers/ci-cd/builds/git-integration/github-integration/).
3. Set the build command to the line below. Workers Builds installs the Node dependencies from `package-lock.json`. For the tested Python version, set the build variable `PYTHON_VERSION` to `3.13`. [Cloudflare build image](https://developers.cloudflare.com/workers/ci-cd/builds/build-image/).

   ```sh
   python3 -m venv .venv && .venv/bin/python -m pip install -r requirements-cloudflare.txt && .venv/bin/python -m scripts.build_cloudflare
   ```

4. Set the deploy command to `npm run deploy:cloudflare`. Cloudflare gives the Worker a `workers.dev` URL and deploys future pushes to the selected branch. [Workers build settings](https://developers.cloudflare.com/workers/ci-cd/builds/configuration/).
5. When the public URL is ready for indexing, set the build variable `SITE_URL` to its HTTPS origin and rebuild. This publishes the canonical URLs and sitemap. Set `CLINIC_MEDIA_APPROVED=true` as a build variable after the clinic approves the prepared gallery photos for public use.

## Deploy the FastAPI app

Deploy the Docker image to a Python ASGI-capable service such as Render or an equivalent container platform. Provision a separate, persistent PostgreSQL database and attach it over a private network. Use the platform’s HTTPS endpoint and a custom domain when available.

1. Add production environment variables through the host secret manager. Set `APP_ENV=production`, `BASE_URL=https://<clinic-domain>`, `SECURE_COOKIES=true`, and `DATABASE_URL=postgresql+psycopg://...`. Set a unique `SECRET_KEY` of at least 32 characters and set `ALLOWED_HOSTS` when the deployment has several approved hostnames. Keep `DEMO_MODE=false`, `APPOINTMENTS_ENABLED=false`, and `INDEXING_ENABLED=false` for private staging. To demonstrate publicly by invitation, use a separately access-controlled deployment with demo mode and a separate database.
2. Configure the platform to build with the Dockerfile, run `alembic upgrade head` once as a release job, and serve the Docker command. Configure `GET /health` for health checks. For a non-container service, install with `pip install -r requirements.txt` and run `uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --no-access-log`. Set Uvicorn’s `FORWARDED_ALLOW_IPS` to the platform’s trusted proxy addresses so the app can recognise HTTPS and apply client rate limits. Terminate TLS at the proxy and redirect HTTP there. Keep the database off the public Internet and use TLS when your managed database requires it.
3. In the platform shell, run `python -m scripts.create_admin --username <staff-username>`. Schedule `python -m scripts.purge_expired --apply` daily against the same database and secrets. Run it without `--apply` to see counts first. Configure the platform or proxy to omit sensitive query strings from logs.
4. After owner verification, enable approved clinic images with `CLINIC_MEDIA_APPROVED=true`. Set `APPOINTMENTS_ENABLED=true` only after the clinic approves the workflow, retention and privacy notices. Set `INDEXING_ENABLED=true` when ready for public search. Keep demo and live credentials separate. Demo and staging noindex directives are separate from access control.

The site uses HTTPS production settings, Argon2id, revocable sessions, CSRF tokens, a shared database rate limit, Content Security Policy and browser security headers. Review the hosting configuration using [OWASP’s session management guidance](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html).

### Backup and restore

Use managed PostgreSQL encrypted backups or an encrypted export from `pg_dump -Fc --no-owner --file=<backup-file> <connection-url>`. Supply database credentials through the host secret manager or a secured client credential file. Keep access limited to authorised operators. Retain backups only for the clinic-approved period.

Test recovery by restoring into an empty **isolated** database with `pg_restore --exit-on-error --no-owner --dbname=<restore-url> <backup-file>`, applying current migrations, running the retention job, and validating the site without allowing notifications. For a live restore, take a new backup of the running database, reconcile changes made after the backup, and switch the application only after validation. Do not place database dumps in the site’s static directory or repository.

### Clinic verification before publication

Use the [clinic-owner verification checklist](CLINIC_VERIFICATION.md) for the doctor profile, clinic availability, ultrasound registration and certificate authorization before release.

Confirm the public name, address, contact number, consultation and diagnostic hours, doctor qualifications and the services actually offered. Review the photos, logo and approved portrait. Confirm the Google Business Profile, rating and review count if displayed. Approve who handles appointment requests, how staff confirm them and how long records and backups are retained. The clinic should approve the privacy notice and terms against applicable Indian data protection requirements before collecting real patient information. See the [official Digital Personal Data Protection Rules](https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf).
