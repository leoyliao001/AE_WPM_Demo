# AE WPM Apache Production Deployment Guide

This is the production deployment reference for AE WPM on Windows. The general
configuration was reviewed on 2026-08-26; the production virtualenv and SQL
Server target were re-verified on 2026-11-09. Keep server-local certificates,
service environment variables, and logs outside Git.

## 1. Production topology

| Layer | Current implementation | Address / location |
|---|---|---|
| Public entry | Windows service `AE_Front_All` (Apache 2.4) | TCP 80 redirects to HTTPS; TCP 443 serves the application |
| Frontend | Vue/Vite production output | `E:\AE_WPM_Demo\frontend\dist` |
| API reverse proxy | Apache `mod_proxy_http` | `/api` -> `http://127.0.0.1:8000/api` |
| Backend | Windows service `AE_WPM` (NSSM -> Waitress -> Django) | Bound only to `127.0.0.1:8000` |
| Backend working directory | Django project directory | `E:\AE_WPM_Demo\backend` |
| Python virtual environment | Production service venv | `E:\AE_WPM_Demo\.venv` |
| Database | SQL Server via `mssql-django` and ODBC | `SCRBAEXDEFRM259`, database `WPM` |

Current server names include `wpmpulse.crb.apmoller.net` (primary, TLS
certificate CN), `wpmworkflow.crb.apmoller.net`, `SCRBAEXDEFRM259.crb.apmoller.net`,
and `10.176.115.28`. Use the production DNS name in user-facing links; do not
make port 8000 reachable from the network.

```mermaid
flowchart LR
	 Browser -->|HTTP :80| Redirect[Apache redirect]
	 Redirect -->|HTTPS :443| Apache[AE_Front_All]
	 Apache -->|static SPA| Dist[frontend/dist]
	 Apache -->|/api| Waitress[AE_WPM: Waitress 127.0.0.1:8000]
	 Waitress --> Django[Django]
	 Django --> MSSQL[SQL Server]
```

## 2. Apache configuration

Apache lives in `C:\Apache24` and is installed as the native Windows service
`AE_Front_All`:

```powershell
Get-Service AE_Front_All, AE_WPM
Get-CimInstance Win32_Service -Filter "Name='AE_Front_All'" |
  Select-Object Name, State, StartMode, PathName
```

The active site files are:

| File | Purpose |
|---|---|
| `C:\Apache24\conf\extra\sites\05-http-redirect.conf` | `*:80` virtual host that permanently redirects to the same HTTPS host/path |
| `C:\Apache24\conf\extra\sites\10-wpm-ssl.conf` | `*:443` WPM virtual host |
| `C:\Apache24\conf\httpd.conf` | Enables required modules and includes the site files |

The HTTPS virtual host must retain these responsibilities:

1. `DocumentRoot "E:/AE_WPM_Demo/frontend/dist"` and a matching allowed
	`<Directory>` block.
2. SPA fallback that rewrites non-files and non-directories to `/index.html`.
	`/api` must remain proxied, not rewritten to the SPA.
3. `ProxyPass` and `ProxyPassReverse` from `/api` to
	`http://127.0.0.1:8000/api`.
4. `ProxyPreserveHost On`, `X-Forwarded-Proto https`, and
	`X-Forwarded-Port 443` so Django receives the original request context.
5. `Timeout 300` and `ProxyTimeout 300`; the chatbot can exceed Apache's
	default 60-second proxy timeout.
6. TLS certificate/key paths under `C:\Apache24\conf\ssl`. Keep private keys
	readable only by the Apache service identity and administrators.
7. The `/assets/node_modules/@maersk-global/icons` alias currently serves MDS
	icons from `frontend\node_modules`. `vite.config.js` also copies icons into
	the build output, so verify the alias after dependency/build changes and
	remove it only after confirming all icons are served from `dist`.

The production browser entry is HTTPS on port `443`; Apache serves the SPA and
proxies its same-origin `/api/*` requests to the loopback-only backend on port
`8000`. Vue pages must use relative `/api/...` URLs. Ports `3002` (Vite) and
`8001` (local Django/SQLite) are development-only and must not be embedded in
production page URLs or frontend API requests. The People Consultation &
Compliance page follows this rule and is served at
`/migration-dashboard/<project-id>/people-consultation-compliance`.

Do not edit the production site config and restart blindly. Validate first:

```powershell
C:\Apache24\bin\httpd.exe -t
C:\Apache24\bin\httpd.exe -S
Restart-Service AE_Front_All
```

Apache logs are in `C:\Apache24\logs`; the relevant production logs are
`wpm-ssl-access.log`, `wpm-ssl-error.log`, `wpm-http-redirect-access.log`, and
`wpm-http-redirect-error.log`.

## 3. Backend service and environment

`AE_WPM` is an automatic NSSM service. Its process should be equivalent to:

```powershell
E:\AE_WPM_Demo\.venv\Scripts\python.exe -m waitress `
  --listen=127.0.0.1:8000 config.wsgi:application
```

Its working directory must be `E:\AE_WPM_Demo\backend`; this makes
`config.wsgi:application` import correctly. The service wrapper and its logs
are under `E:\Apps\services\wpm`. Inspect service state and its listener:

```powershell
Get-Service AE_WPM
Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 8000 -State Listen |
  ForEach-Object {
	 Get-CimInstance Win32_Process -Filter "ProcessId=$($_.OwningProcess)"
  } | Select-Object ProcessId, CommandLine
```

The Django process loads `E:\AE_WPM_Demo\.env` during settings
initialization. This single Git-ignored file contains the active SendGrid API
key and the chatbot's LLM configuration; use `.env.example` as its non-secret
template. A Windows service environment variable takes precedence over the
value in `.env`, so either manage the secret there or keep the service variable
unset and manage the Git-ignored `.env` file. Do not store the active key in
source control.

Production environment values are:

| Variable | Production requirement |
|---|---|
| `DJANGO_DEBUG` | `False` |
| `DJANGO_SECRET_KEY` | Unique high-entropy secret |
| `DJANGO_ALLOWED_HOSTS` | Exact production DNS names/IPs; do not use `*` |
| `DJANGO_CORS_ORIGINS` | Exact HTTPS application origin(s) only |
| `DJANGO_DB_ENGINE` | SQL Server (`mssql`, or `config.sql_server` when domain authentication is configured) |
| `DJANGO_DB_NAME` | `WPM` |
| `DJANGO_DB_HOST` | `SCRBAEXDEFRM259` |
| `DJANGO_DB_DRIVER` | `ODBC Driver 18 for SQL Server` |
| `DJANGO_SENDGRID_API_KEY` | SendGrid secret stored in `.env`, service environment, or an approved secret store |
| `LLM_PROVIDER` | Pulse Assistant provider: `dify`, `openai` (legacy) or `disabled` (paused; current) |
| `PULSE_DIFY_API_URL`, `PULSE_DIFY_API_KEY` | Dify service API base and the Pulse Assistant app key (Dify → API Access); used when `LLM_PROVIDER=dify` |
| `LLM_API_URL`, `LLM_API_KEY`, `LLM_MODEL_NAME` | Legacy OpenAI-compatible endpoint; used when `LLM_PROVIDER=openai` |
| `DJANGO_CA_BUNDLE` | Absolute path to the corporate TLS-inspection CA bundle used for SendGrid HTTPS |
| `DJANGO_DEFAULT_FROM_EMAIL`, `DJANGO_MIGRATION_INTAKE_NOTIFY_TO` | Approved sender and recipients |
| `DJANGO_HTTPS_PROXY` | Corporate proxy only when required for outbound SendGrid HTTPS |

When changing NSSM environment variables, set the **complete**
`AppEnvironmentExtra` value in one operation: `nssm set ... AppEnvironmentExtra`
replaces the existing block. Restart `AE_WPM` after a change; use `-Force` if
Windows reports dependent services.

The service currently runs as `LocalSystem` and SQL Server uses Windows Trusted
Connection. Ensure the SQL Server grants the server machine account the required
database permissions before running migrations. Do not use the repository's
`backend/db.sqlite3` as a production database.

### Service Catalogue search and inserts

The Service Catalogue grid loads only distinct filter options on entry.
Clicking **Search** fetches the matching rows; leaving all six filters on
**All** fetches the entire catalogue. The search filters are applied server-side.

The Service Catalogue grid can save a new row with only `Catalogue` filled in.
The grid and FPO approval share an insert helper that populates the legacy
`direction`, `average_handle_time`, and `task_name` columns when present.
These are not grid fields. No schema change is needed for this compatibility fix.

The **Download Template** and **Batch Upload** actions use a single-sheet `.xlsx`
with the same eight editable column headers as the grid. Use plain text, keep
the headers unchanged, and upload up to 2,000 nonempty rows per file. The file
and its parsed JSON payload must each be at most 2 MiB. The upload endpoint
validates the batch again and inserts it in one transaction. It never updates
or deduplicates records; importing the same file twice appends both batches.

### Opportunity Assessment productive hours

Both scoping methods default new rows to `0` productive hours per FTE per
month. Editors can change the value per row or via CSV. Save accepts incomplete
drafts; Lock (submission) requires positive hours on every active row, in
addition to the existing completeness checks. FTE uses the entered per-row
hours and is not calculated at zero. Existing saved hours are preserved.
This change needs both a frontend build and backend restart, but no database
migration.

### Pulse Assistant LLM provider

Pulse Assistant (`/api/migration-chatbot/chat/`) calls the LLM through
`backend/api/services/llm_service.py`. `LLM_PROVIDER` in `.env` selects the
backend:

- `dify`: the Dify Chatflow app **Pulse Assistant**
  (`https://dify-devs.maersk.io`, workspace *GSC - CI - China*). Its start node
  has a required paragraph input `instructions`, which the LLM node uses as the
  system prompt; the backend sends its system prompts there and the conversation
  as the query. Each call is stateless. Keep that input when editing the app,
  and publish the app after changes.
- `openai` (legacy): the previous OpenAI-compatible `/chat/completions`
  endpoint configured by `LLM_API_URL`, `LLM_API_KEY` and `LLM_MODEL_NAME`. Its
  code and settings are kept for switching back.
- `disabled` (current in production): Pulse Assistant replies that it is
  temporarily unavailable. No project data is read and no external request is
  made. This takes effect on the next question without a restart. Production is
  paused here until real WPM data on the dev Dify instance
  (`dify-devs.maersk.io`, model `dev-gpt-5.2-ed-shared`) is approved.

To switch providers, change `LLM_PROVIDER` (make sure the matching key is
valid), then run `Restart-Service AE_WPM -Force`. No database migration or
frontend build is needed.

## 4. Standard release procedure

Run from an elevated PowerShell session on the production server. Schedule a
maintenance window for schema changes or changes that are not backward
compatible.

1. Record the current Git revision, back up the SQL database according to the
	DBA procedure, and keep the prior frontend build available for rollback.
2. Fetch the approved revision and inspect the change set:

	```powershell
	Set-Location E:\AE_WPM_Demo
	git fetch --all --prune
	git status
	git log -1 --oneline
	```

3. Update the approved branch/revision using the team's Git workflow. Do not
	overwrite server-only settings, certificates, service files, or production
	secrets.
4. Update Python dependencies in the existing production venv when
	`requirements.txt` changed:

	```powershell
	E:\AE_WPM_Demo\.venv\Scripts\python.exe -m pip install -r E:\AE_WPM_Demo\requirements.txt waitress
	```

5. Apply Django migrations against MSSQL. Run them in the production service
	identity or an approved account that has the same SQL Server permissions:

	```powershell
	Set-Location E:\AE_WPM_Demo\backend
	E:\AE_WPM_Demo\.venv\Scripts\python.exe manage.py migrate --database=default
	E:\AE_WPM_Demo\.venv\Scripts\python.exe manage.py import_user_name_list `
	  --source "E:\AE_WPM_Demo\refer doc\exportGroupMembers_2026-11-9.csv"
	```

	The user-name-list import is a one-time seed operation. It preserves rows
	with blank email addresses and refuses to run when `user_name_list` already
	contains records, preventing accidental duplicate imports.

6. Install frontend dependencies only when lock/package files changed, then
	build the SPA:

	```powershell
	Set-Location E:\AE_WPM_Demo\frontend
	npm ci
	npm run build
	```

	If Windows locks files in `dist`, stop Apache only for the build, then start
	it again even when the build fails:

	```powershell
	Stop-Service AE_Front_All
	npm run build
	Start-Service AE_Front_All
	```

7. Restart the backend so Waitress loads the new Django code, validate Apache
	configuration if it changed, then restart Apache only when needed:

	```powershell
	Restart-Service AE_WPM -Force
	C:\Apache24\bin\httpd.exe -t
	Restart-Service AE_Front_All
	```

8. Execute the verification checklist below before declaring the release
	complete.

## 5. Release verification and rollback

For Resources navigation changes, verify that **Action > View** in **TAA View**
opens the project's **HR / TAA** tab, while **Resources / FTE** opened from
**Toll Gates** still defaults to **Execution**.

Run these tests locally on the server, then repeat the HTTPS checks from a
separate client on the production network:

```powershell
Get-Service AE_Front_All, AE_WPM
curl.exe -fsS http://127.0.0.1:8000/api/health/
curl.exe -fsSI http://127.0.0.1/
Resolve-DnsName wpmpulse.crb.apmoller.net
curl.exe --noproxy '*' -fsS https://wpmpulse.crb.apmoller.net/api/health/
curl.exe --noproxy '*' -fsSI https://wpmpulse.crb.apmoller.net/
```

If the server is not configured to resolve the production DNS name yet, verify
the deployed listener with the certificate-covered IP as a temporary fallback:

```powershell
curl.exe --noproxy '*' -fsS https://10.176.115.28/api/health/
curl.exe --noproxy '*' -fsSI https://10.176.115.28/
```

Expected results:

- Both services are `Running` and `Automatic`.
- Backend health JSON contains `"status":"ok"` (it may include an additional
	human-readable `message`).
- HTTP returns a 301 redirect to HTTPS.
- HTTPS returns the SPA and `/api/health/` returns the same health JSON.
- Test a client-side route by refreshing it directly; it must render the SPA,
  not an Apache 404.
- Refresh `/migration-dashboard/<project-id>/people-consultation-compliance`
  in the production browser; the page must load from HTTPS `443`, and its
  checklist API requests must pass through Apache to `127.0.0.1:8000` without
  any request to development ports `3002` or `8001`.
- Inspect the latest lines of Apache's `wpm-ssl-error.log` and the NSSM
  `ae-wpm-stderr.log` for errors.

For a frontend-only fault, restore the saved previous `frontend\dist` build and
restart Apache. For a backend code fault, return to the prior approved revision,
reinstall its dependencies if needed, then restart `AE_WPM`. Treat database
migration rollback as a separate, DBA-approved operation; do not improvise
schema rollback during an incident.

## 6. Production readiness checklist

- [ ] `DJANGO_DEBUG=False`, a unique `DJANGO_SECRET_KEY`, exact hosts, and exact
  CORS origins are configured outside source control.
- [ ] SendGrid credentials are not in source files or command history. Rotate
  any key that was ever committed or disclosed.
- [ ] TLS certificate covers the published DNS name, has a renewal owner, and
  Apache can read the renewed files before the old certificate expires.
- [ ] Only 80/443 are exposed in Windows Firewall; port 8000 remains loopback
  only.
- [ ] SQL Server backup/restore and service-account database permissions are
  verified.
- [ ] `httpd.exe -t`, local health, HTTPS health, and a browser smoke test pass.
- [ ] Current revision, deployer, migration result, and validation result are
  recorded in the release ticket.

## 7. Development port safety

On the deployment machine, `8000` is reserved exclusively for `AE_WPM` and
MSSQL. `backend/manage.py runserver` defaults to `127.0.0.1:8001` for local
development with SQLite. Never start a development server on 8000. To point
Vite at the production backend for an approved troubleshooting session, use:

```powershell
Set-Location E:\AE_WPM_Demo\frontend
$env:VITE_API_TARGET = 'http://127.0.0.1:8000'
npm run dev
```
