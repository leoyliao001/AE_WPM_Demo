# AE WPM Demo

A full-stack Migration Portal demo with a separated frontend and backend: Vue 3 + Vite + MDS on the frontend, Django 5 + Django REST Framework on the backend.

---

## Browser testing

Reuse the existing browser tab for the target environment, even if it is not
active. Navigate or refresh in that tab when safe to do so. Do not open a
duplicate tab or window for testing or post-deployment verification. If the
tab is not shared, ask the user to share it.

## Back navigation

Show the page-level Back button only in the global top bar. Use
`PageShell` with `back-link-to-topbar` or `useTopbarBackLink` for custom shells.
Do not duplicate the Back button in content headers or report heroes.

## Updating the Dev Record

Update the **Dev Record** worksheet in the repository workbook
[Dev record.xlsx](<./Dev record.xlsx>) at
`E:\AE_WPM_Demo\Dev record.xlsx`. Do not update the former shared Teamsite
workbook.

1. Review the requested changes against the conversation and implementation.
   Record the actual request date and distinguish completed code, testing and
   deployment. Do not describe a proposed or unverified change as completed.
2. Open the local workbook in Excel and inspect the **Dev Record** worksheet.
   Find the first completely empty row after the last record, checking columns
   A through D. This is an append-only log: do not overwrite, delete, reorder
   or revise existing entries. If the append position or a concurrent edit is
   unclear, stop and confirm before writing.
3. Append one row per page or coherent change, in date order when possible:

   | Column | Header | Entry |
   |--------|--------|-------|
   | A | `request date` | Actual request date, using the sheet's date format, e.g. `12/14/2026`. |
   | B | `change` | Page and concise change title. |
   | C | `status` | Match the sheet's existing wording, such as `finished` for implemented work or `pending` for unfinished work. |
   | D | `details` | Summarize behavior, permissions, validation and affected pages as relevant. Note pending deployment, required migrations and known risks explicitly. |

   A `finished` implementation is not necessarily deployed: state that
   separately in **details**. Preserve historical dates rather than using the
   date the spreadsheet is edited.
4. Use the Name Box to navigate to the new cells, enter the values, and commit
   each edit. For long descriptions, select the newly added rows, enable **Home
   > Wrap Text**, then use **Format > Auto Fit Row Height**. Preserve the
   existing columns and formatting elsewhere.
5. Re-read the new cells and dates, confirm no existing entries were changed,
   save the workbook, and verify the save completed. If the workbook is locked
   or saving fails, report the limitation rather than claiming the update
   succeeded.

---

## Opportunity Assessment task scoping

Owner comes from the project's saved Stakeholder Registration Migration Managers, not regional Product Ownership. Reloading reflects reassignment; no assignment displays `Unassigned`. Saving synchronizes the owner on active task rows.

The assessment page reuses `refer doc/WPM_Pulse_OA_Task_Scoping.html`, including its complete 1,670-task catalogue and both scoping methods. Keep that file in the deployed repository: Vite bundles the UI, and the backend reads its catalogue to validate immutable task taxonomy. Restart the backend and rebuild the frontend together when changing the template.

**Save Draft** persists the entire assessment without locking and synchronizes
the active task rows for downstream pages. **Complete Artefacts** validates every
row of the active method, requires at least one task, and saves and locks the page.
Location, task details, readiness, frequency, unit, positive volume and task
time, and the migration decision must be complete; a No decision also requires
an exception. Catalogue groups are all checked. Saved draft and failed-lock
validation issues appear in the top-bar reminders. Project Phases and Gantt
share the same assessment status: actual task input is In progress and a manual
Lock is Secured; choosing a method or generating untouched catalogue rows does
not start the assessment. Existing locked records remain locked.

Apply migration `0056_opportunity_assessment_scope` before deploying the new page. `opportunity_assessment_scope` stores both method datasets, the active method and a revision per project. Saving also synchronizes the active method into `opportunity_assessment`; the other method remains in the project snapshot to avoid double counting in downstream consumers. New row fields, including country, migration decision and exception, are retained in `scope_details`. Existing task rows and their legacy details are retained on first load.

Save Draft and Reload use the authenticated project `opportunity-assessment/task-scope/` API, not browser local storage. The intake requestor, assigned Migration Managers and Super Admins can open the assessment. Only the requestor and Super Admins can edit and save drafts; only assigned Migration Managers and Super Admins can complete the page or unlock it with a reason. The lock notice shows the saved Migration Manager email addresses used for this permission. Stale revisions are rejected instead of silently overwriting another edit. CSV import/export uses the supplied template format and locks uploads to the project's migration request ID.

Reload, Save Draft, and Complete Artefacts (or Unlock for a locked assessment)
are in the top toolbar alongside Edit. Download template, Bulk upload, and
Export are shown only during an active edit session on an unlocked assessment
that the user can edit. Download template and Export include every row in the active scoping method,
including all catalogue country groups, regardless of filters or selections.
CSV files include scope row IDs and catalogue references to distinguish
otherwise identical catalogue entries; keep these identifiers and the hierarchy
columns unchanged when editing existing rows. Older files without identifiers
are accepted only when their hierarchy matches a unique catalogue entry. To
add a task, leave its scope row ID blank and provide its matching catalogue
reference and hierarchy; catalogue uploads update existing country groups only.
Missing editable columns leave their values unchanged, while blank editable
cells clear them. Calculated fields are not imported. The whole file is checked
before any draft changes are applied; errors identify the CSV lines to correct.
A successful upload still requires Save Draft or Complete Artefacts to persist and synchronize it.

FTE follows the supplied template: `volume * monthly frequency * minutes per unit / 60 / 140`. The 140 productive hours per month is the template's current assumption; confirm it before adopting a different organization-wide FTE standard.

## Prerequisites (Windows)

This guide targets **Windows** with **Command Prompt (CMD)**. Install the following before you start:

| Tool | Recommended version | Purpose |
|------|---------------------|---------|
| **Python** | 3.10 – 3.13 (verified on 3.13.5) | Run the Django backend |
| **pip** | Bundled with Python | Install Python dependencies |
| **Node.js** | 18.x or 20.x LTS | Run the frontend dev server |
| **npm** | Bundled with Node.js | Install frontend dependencies |

Optional: **Git** — clone and manage the codebase.

> **Note:** The frontend depends on internal Maersk npm packages such as `@maersk-global/mds-components-core`. Make sure your corporate npm registry or `.npmrc` is configured; otherwise `npm install` may fail.

---

## Project structure

```
AE WPM Demo/
├── backend/                    # Django backend
│   ├── api/                    # API app
│   │   ├── views/              # View functions (one module per frontend feature)
│   │   ├── routes/             # URL patterns per feature (included from urls.py)
│   │   ├── urls.py             # Main API router — mounts all feature routes
│   │   └── models.py
│   ├── config/                 # Django settings
│   └── manage.py
├── frontend/                   # Vue 3 frontend
│   ├── src/
│   │   ├── components/         # Shared components (AppHeader, PageShell, etc.)
│   │   ├── views/              # Pages (one .vue per route)
│   │   ├── router/             # Frontend routes (index.js)
│   │   └── data/               # Mock data for demos
│   ├── package.json
│   └── vite.config.js
├── requirements.txt            # Python dependencies
└── README.md
```

---

## Setup (Windows)

All commands below assume **CMD**. If your project path contains spaces, keep the quotes around the path.

### 1. Backend — install dependencies

Open **Command Prompt** and run:

```cmd
REM Go to project root
cd /d "c:\fcous\AE WPM Demo"

REM Create and activate a virtual environment (recommended)
python -m venv .venv
.venv\Scripts\activate.bat

REM Install Python packages
pip install -r requirements.txt
```

| Package | Version range | Description |
|---------|---------------|-------------|
| Django | `>=5.2,<6` | Web framework |
| djangorestframework | `>=3.16,<4` | REST API |
| django-cors-headers | `>=4.0,<5` | CORS support (allows frontend on port 3002) |

### 1b. Backend — the local database

`backend/db.sqlite3` **is** committed to the repository, so a fresh clone
already has the demo data and runs without any setup. After a pull, just
apply any migrations that came with it:

```cmd
cd /d "c:\fcous\AE WPM Demo\backend"
python manage.py migrate
```

To rebuild the database from scratch, delete `db.sqlite3` and reload the
fixture:

```cmd
python manage.py migrate
python manage.py loaddata scripts\api_data_dump.json
```

> Two caveats, because the database is versioned:
>
> - `db.sqlite3` is binary, so two people changing data on the same branch
>   produce a conflict Git cannot merge. Coordinate before committing it.
> - `scripts/api_data_dump.json` is an older snapshot, not a live export — it
>   can lag behind what is in `db.sqlite3`.
>
> Production does not use SQLite at all; the **AE_WPM** service runs against
> MSSQL (see **Port policy**).
>
### 1c. Sync the pulled changes to SQL Server

Production does not use `backend/db.sqlite3`. After pulling a revision that
contains new Django migration files, run the migration against SQL Server from
an elevated PowerShell session on the application server
`SCRBAEXDEFRM249`. The production service uses the repository virtual
environment at `E:\AE_WPM_Demo\.venv` and connects to SQL Server on
`SCRBAEXDEFRM259`.

```powershell
Set-Location E:\AE_WPM_Demo\backend

# Confirm the database connection and see what will be applied.
& E:\AE_WPM_Demo\.venv\Scripts\python.exe manage.py showmigrations api
& E:\AE_WPM_Demo\.venv\Scripts\python.exe manage.py migrate api --plan

# Apply pending migrations to the configured SQL Server database.
& E:\AE_WPM_Demo\.venv\Scripts\python.exe manage.py migrate api --verbosity 1

# Verify the application and confirm that no migrations remain pending.
& E:\AE_WPM_Demo\.venv\Scripts\python.exe manage.py check
& E:\AE_WPM_Demo\.venv\Scripts\python.exe manage.py showmigrations api
& E:\AE_WPM_Demo\.venv\Scripts\python.exe manage.py migrate api --plan
```

The SQL Server target is configured through the server `.env` file and/or
service environment variables, including `DJANGO_DB_NAME`, `DJANGO_DB_HOST`,
`DJANGO_DB_DRIVER`, and `DJANGO_DB_EXTRA_PARAMS`. Do not replace these with
the local SQLite database or commit secrets to the repository. The account
running the command must have the same SQL Server permissions as the `AE_WPM`
service, which normally uses Windows Trusted Connection.

L&D Knowledge Transfer plans, process entries and scores are stored per project
in SQL Server (`learning_capability_record`). Evidence file contents use the
configured Django media storage; their project association and metadata are
stored in SQL Server. Only the Migration Manager assigned in Stakeholder
Registration or a Platform Super Admin can save L&D records. TAA Resources
continues to use the existing project `ProjectResources` database record.
The Knowledge Transfer Attachments panel is shared across all tabs for a project.
Choose Edit → Add files → Save Draft to append multiple files (5 MB each). Project
viewers can download each file. These attachments do not count as score evidence.
Save Draft does not complete the artefact. Complete Artefact checks all current
Resource cohorts for four saved completions: Foundational Training, Area
Knowledge Transfer, GSC scores and Area scores. It then locks the page and
marks Knowledge Transfer complete in Toll Gates. Unlock requires a reason
and preserves existing cohort completions. Individual cohort actions still
control their Gantt Actual dates.
Use Reload in the page header to fetch the latest saved data; the page asks
before discarding unsaved changes.

Baseline & KPIs is stored per project in SQL Server (`baseline_kpi_record`).
Migration `0081_baselinekpirecord` creates its persistence table. KPI setup is
limited to the assigned Area POC, Area SME, Migration Manager, or Super Admin.
The Process dropdown contains selected L3 values from the project's active
Opportunity Assessment scoping method and supports selecting multiple L3
values per KPI.
Saving a completed setup locks its KPI definition fields; only the assigned
Migration Manager or a Super Admin can unlock them, and each required unlock
reason is retained in the record. Weekly results remain editable for assigned
GSC SMEs, GSC Leaders, or Migration Managers while the setup is locked.
Additional Comments (up to 500 characters per KPI) are persisted in the same
record. These values use the existing JSON state and do not require a schema
migration. Hypercare extensions remain limited to assigned GSC SMEs, GSC
Leaders, or Migration Managers. Apply pending migrations using the SQL Server
procedure above after deploying code that includes a migration. Migration
`0082_remove_weekly_kpi_comments` removes legacy weekly comment entries from
the record's JSON state; weekly results no longer store corrective-action
comments.

### Reusable project page edit sessions

Project Phases uses one edit lease per project and page, shared across every
phase that links to that page. It covers Baseline & KPIs and Knowledge Transfer,
plus Stakeholder Registration, Opportunity Assessment, Scope Statement, Business
Case, Project Charter, People Consultation & Compliance, Resources, Access &
Enablement, Safety & Resilience, Gantt, Decisions & Agreements (BAU Controls),
and project-side Approvals. Lessons Learnt is not covered. Opening a covered page is read-only;
an eligible editor chooses **Edit**, and **Finish editing** releases the lease.
The existing setup locks, Group source rules, role permissions, and revision
checks still apply. The page shows the current editor's email and remaining time.
Viewers can manually refresh the lock status. The 10-second auto-refresh switch
is off by default; while off, a status request is made 45 seconds after the last
manual or automatic request. Switching it on checks every 10 seconds. This
preference resets when the page is reopened and does not change the editor's
heartbeat or the lease expiration.
Local changes are not persisted until the relevant existing save action succeeds.
There is no automatic draft recovery: finishing or leaving with unsaved inputs
requires confirmation, and an expired or revoked session retains visible inputs
until the user chooses to reload.

The database stores one `ProjectPageEditLease` per project and page, with the
owner's email, a hash of a random per-session token, an absolute ten-minute
deadline, and a 75-second heartbeat deadline. The client sends a heartbeat every
20 seconds; a heartbeat never extends the ten-minute deadline. Normal exit
attempts a best-effort release, while disconnects, browser crashes and failed
exit requests are recovered by the heartbeat deadline. A temporary network
failure pauses editing until the session is verified. Once either deadline
passes, a new editor can acquire the lease and stale tokens cannot save or
release it. Server time and transactional validation are authoritative; the
displayed countdown is informational.

The lease endpoint is `/api/migration-dashboard/projects/<project_id>/edit-lease/<page>/`.
It provides status plus acquire, heartbeat and release actions. For pages other
than Baseline, a Super Admin can end another session by supplying an audited
reason; this does not bypass page permissions or business locks. In-page writes
(including evidence uploads, comments, reviews, and sign-off) require the token.
The additional pages use `X-Project-Edit-Token`; Baseline and Knowledge Transfer
retain their original token transport. The server checks the token inside the
same transaction as the write;
project row locking serializes acquisition, writes and administrator overrides.
Database administration of Baseline records normally works as before; if an
active session exists, create, update or delete requires an override reason.
The operation and session revocation are atomic, and
`ProjectPageEditLeaseAudit` records the administrator, previous editor, action,
reason and time even if the Baseline record is deleted.

Admin forms for Business Case and Project Charter acquire the same lease as
their phase pages. Other maintenance saves and deletes that do not acquire a
lease wait for an active session to end, or require an audited Super Admin
override. The edit lease is separate from business locks, submission states,
permissions, and optimistic revision checks. Reads, downloads, exports and the
independent Approvals workflow remain available under their existing permissions.
On Approvals, project editors share one `approvals` session per project.
After BPM approves, the Migration Manager, project WPM Focal or Super Admin
can choose either final review order or upload manual email approval.
Only the manager or Super Admin can cancel an approach or request PIDs;
BPM reviewers can also update PIDs. Choose **Edit** before these
actions and **Finish editing** to release. Approval decisions, including
comments, returns, rejections and the separate final review, do not require
this session. The workflow version check still applies to project-side saves.

The standalone personal review trays are `/approval-cycle/gsc-head-1` and
`/approval-cycle/elt` (queue scopes `gsc_head` and `elt`). The project's
reviewers are the people in the locked **GSC Head-1** and **ELT** roles in
Stakeholder Registration; Approval Input ELT / GSC Head columns are not used for
project routing. Unlocked or N/A roles have no reviewer. BPM still comes from
Approval Input. Regular users see
only projects assigned to them for that tray's role, including when viewing
their own past decisions. Super Admins see all pending, approved and returned
projects in each tray, regardless of the assigned reviewer. Only the current
assigned reviewer can act; Super Admin visibility does not grant decision rights.
The next review starts after the first approval. Returns require a comment and
reopen the previous stage. Manual approvals do not enter either tray.
On Welcome, Leadership Hub links to Migration Dashboard
for the three reports and [Approvals](/approvals) for the ELT Approval and
GSC Head-1 Approval cards. Both approval pages link back to Approvals.

While online final reviews are pending, the visible Approvals detail page
checks the selected project every 10 seconds and on return to the tab.
It refreshes the tracker and history on a workflow version change, pausing
while forms are open, changes are unsaved or a write is in progress.

For a `[TEST] ` project only, an operator can provision `testFinalReviewer`
in that workflow's `project_approval` JSON to assign both online reviews
to one tester. This is not an API input. Remove the key after testing to
restore Stakeholder Registration routing. The normal review order still applies.

Resources cannot be confirmed or reopened while a Gantt edit session is active,
because these actions change the availability of the saved cohort plan.
The Gantt grid and its step counts exclude the plan's own `phase-gantt`
marker, which remains available for lifecycle tracking and Project Charter.

The Gantt page is organised as Stage → Artefact → Milestone → Cohort
(`backend/api/services/gantt_milestones.py`). Milestone plans (start/end date or
ISO week, Responsible Owner) are saved in `ProjectGanttPlan.milestones`, and the
legacy week-based `tasks` are derived from them for the other consumers.
Single-milestone artefacts complete when their page is locked or confirmed.
Derived milestones (`backend/api/services/gantt_derived.py`) take their Actual
from the artefact page: Resources Execution / HR-TAA per-cohort **Complete**
(`complete_cohort` / `reopen_cohort` actions, which lock that tab's fields for the
cohort) and per-cohort Area submit; Baseline & KPIs setup save (definition) and
per-KPI **Close Hypercare** (`close_hypercare` / `reopen_hypercare`; the cohort
completes when all its KPIs are closed); Safety & Resilience questionnaire submit
and resilience Reviewed. Knowledge Transfer plan milestones follow the per-cohort
**Complete** on the GSC L&D — Foundational Training and Area — Knowledge Transfer
tabs (`complete_cohort` / `reopen_cohort` on the learning-capability API; a reopen
needs a reason, and completed cohort plans are locked). Knowledge Transfer score
milestones and Lessons Learnt are
completed per cohort through
`POST /api/migration-dashboard/projects/<id>/gantt/milestones/<milestoneId>/completion/`,
which records Completed By and Completed At. Apply migration
`0099_gantt_milestones` before deploying.

Deploy frontend and backend together and apply migration
`0088_projectpageeditleaseaudit_projectpageeditlease` before enabling the
feature. All application instances must share the same database. Edit ownership
also requires synchronized application server clocks. Edit ownership uses the
existing SSO email resolution; the production gateway must authenticate
and protect identity headers/tokens, since the current email helper itself does
not verify JWT signatures. Do not rely on browser state for access enforcement.

If the migration command reports a historical migration-record or schema
inconsistency, inspect the database before making manual changes. The
repository helper [`repair_and_migrate_mssql.py`](backend/scripts/repair_and_migrate_mssql.py)
is for that specific recovery case; it is not the normal release command.
Never delete migration records or alter production data to force a migration
without an approved database backup and DBA-reviewed recovery plan.

### 2. Frontend — install dependencies

Because the frontend uses private packages from GitHub Packages (Maersk scope),
you must authenticate npm before running `npm install`.

#### 2a. GitHub Packages login for `@maersk-global`

What you need:

- A GitHub account that can access Maersk packages.
- A GitHub Personal Access Token (PAT) with at least `read:packages`.
- If your org requires it, include `repo` scope as well.

Recommended one-time setup in PowerShell:

```powershell
# If your network needs a corporate proxy, set these first.
npm config set proxy http://10.0.11.1:9400
npm config set https-proxy http://10.0.11.1:9400

# Route Maersk package scopes to GitHub Packages.
npm config set @maersk-global:registry https://npm.pkg.github.com
npm config set @Maersk-Global:registry https://npm.pkg.github.com

# Login (interactive)
npm login --registry=https://npm.pkg.github.com --scope=@maersk-global --auth-type=legacy
```

During `npm login`, enter:

- Username: your GitHub username
- Password: your GitHub PAT
- Email: your GitHub email

Quick verification:

```powershell
npm ping
npm whoami --registry=https://npm.pkg.github.com
```

If `npm install` fails with `401 Unauthorized`, run `npm login` again.
If it fails with `ETIMEDOUT`, check proxy settings and retry.

In the same or a new CMD window:

```cmd
cd /d "c:\fcous\AE WPM Demo\frontend"
npm install
```

| Package | Description |
|---------|-------------|
| `vue` | Vue 3 framework |
| `vue-router` | Client-side routing |
| `vite` | Build tool and dev server |
| `@maersk-global/mds-components-core` | Maersk Design System components (`mc-button`, `mc-top-bar`, etc.) |
| `axios` | HTTP client for API calls |

> `element-plus` and `handsontable` are legacy dependencies from an earlier import and are not used by the current pages. They can be removed in a future cleanup.

### 3. Start the app (two CMD windows)

**Window 1 — Backend:**

```cmd
cd /d "c:\fcous\AE WPM Demo\backend"
REM Activate venv if not already active
..\.venv\Scripts\activate.bat
python manage.py runserver
```

Backend URL: **http://127.0.0.1:8001**

> **Ports are split between dev and production — do not share 8000.**
> On the application server `SCRBAEXDEFRM249`, the Windows service **AE_WPM**
> (Waitress) permanently owns `127.0.0.1:8000` and connects to SQL Server on
> `SCRBAEXDEFRM259`. Windows lets a second
> process bind a port that is already listening *without any error*, so a
> `runserver` on 8000 would silently run alongside the service and requests
> would be split at random between two backends using two different databases.
>
> `manage.py runserver` therefore defaults to **8001** and refuses to start if
> the port is already taken. See **Port policy** below.

### Migration Intake Program

The optional **Program** field sits beside **Project name** and is shown in the
submission preview. It is selected from the active Program catalogue. Leaving
it blank saves the Project name as the Program. Migration `0097_intake_program`
also fills missing Program values on existing submissions without overwriting
populated values.

### Migration Intake option catalogue

Migration `0112_migration_intake_options` creates the database-backed option
catalogue and seeds it from the existing Intake JSON files, language list, and
distinct Program values already stored on platform projects. Apply it before
deploying the dynamic option APIs and frontend. Super Admins maintain the
catalogue from **Project Attributes > Migration Intake Options**. Parent-child
relationships are enforced for Region → Area → Country / default Location
Strategy and Function → Product. Deactivation is soft, preserving historical
project values; active parents with active children cannot be deactivated.
New Intake forms and related option consumers load active choices from the API.

### Migration Intake submit email notification (SendGrid)

When a Migration Intake request is submitted, backend now sends an email notification.

Required environment variables for backend process:

- `DJANGO_EMAIL_HOST=smtp.sendgrid.net`
- `DJANGO_EMAIL_PORT=587`
- `DJANGO_EMAIL_HOST_USER=apikey`
- `DJANGO_EMAIL_HOST_PASSWORD=<your_sendgrid_api_key>`
- `DJANGO_EMAIL_USE_TLS=True`
- `DJANGO_DEFAULT_FROM_EMAIL=noreply@maersk.com`
- `DJANGO_MIGRATION_INTAKE_NOTIFY_TO=<comma-separated team emails>`

Notes:

- Email subject includes migration ID, for example: `Migration Request MIR-20260808-001 - New Submission`.
- Email body includes submitted intake details (project, scope, products, countries, location strategy, Migration Ambition, and more).

**Window 2 — Frontend:**

```cmd
cd /d "c:\fcous\AE WPM Demo\frontend"
npm run dev
```

Frontend URL: **http://localhost:3002** — open this in your browser.

### Project Charter

- Toll Gates > Initiate > Project Charter opens `/migration-dashboard/:id/project-charter`.
- Drafts show live Intake, Stakeholder Registration, Scope, Gantt and Business Case
  data. Saving stores Charter-owned vision, notes and editable additional criteria
  without locking. Regenerate changes the local vision only until saved.
- Only the original requestor can submit. The draft must first be saved against
  current sources, with vision and at least one additional
  criterion, plus locked complete Scope, an approved Business Case and all four
  sign-off roles locked. Phase notes are optional. Missing required items are
  shown without submitting.
- **Complete Artefact** locks a complete page snapshot without starting a separate approval or
  sign-off. Critical source changes mark the locked snapshot Needs review; normal
  Gantt task progress alone does not. Unlock requires a reason and is restricted
  to the assigned Migration Manager or a Super Admin. It discards the snapshot,
  retains Charter-owned fields and audit metadata, and shows live sources again.
  Earlier locked snapshots are not archived. The audit history remains available
  even if an unlocked Charter is deleted and later recreated.
- The requestor, assigned Migration Manager and Project Charter maintainers can
  edit unlocked drafts. Assigned sign-off role members can view read-only even
  before their role is locked. The Admin editor obeys the same lock and rejects
  deletion while locked. Project Phases and Gantt show saved drafts as In progress
  and locked Charters as Secured, with a separate Needs review warning.
- Apply backend migrations before deploying this feature.

### People Consultation & Compliance

- Save draft stores changes across the checklist without locking the page;
  evidence files are saved immediately on upload. A confirmed item
  requires a completion date and evidence or an outcome; saving it freezes that
  item until it is reopened with a reason.
- Complete Artefact locks the entire page without starting an approval. Open
  items are allowed only after an explicit warning is acknowledged; they remain
  visible as warnings on Project Phases and Gantt.
- Only the assigned Migration Manager or a Super Admin can unlock the page,
  with a reason recorded in the audit history. Individually confirmed items
  remain frozen until reopened. Older checklist confirmations are not
  automatically locked after migration and must be confirmed again.
- Apply migration `0092_people_consultation_page_lock` before deploying.

### Lessons Learnt database

- Project submissions are limited to one lesson per project. Admins with the
  `lessons_learnt` table permission can browse, add, edit and delete records in
  `/lessons-learnt-database`, linked from `/project-attributes`.
- Admins may create multiple records for a project; the project Lessons Learnt
  page displays the most recently saved record. Deleting the latest entry reveals
  the next most recent entry, if one exists.
- Run backend migrations before opening the maintenance page.

### BAU Controls

- Each migration project has one BAU Control Agreement. Project teams use **Save
  Draft** (no required fields) and **Complete Artefact**, which requires every
  field except the escalation note plus Area and GSC acceptance, then locks the
  page and completes Decisions & Agreements on the Gantt and Toll Gates.
  **Unlock** requires a reason, returns the agreement to draft and is recorded
  in the agreement audit log. Saving a completed agreement is rejected until it
  is unlocked.
- Users with the `bau_control_agreement` table permission can create, edit, and
  delete agreements in `/bau-controls-database`, linked from `/project-attributes`.
- Run backend migrations before opening the project form or maintenance page.

### Baseline & KPIs database

- Users with the `baseline_kpis` table permission can create, view, edit and delete
  project Baseline & KPI records in `/baseline-kpis-database`, linked from
  `/project-attributes`.
- The maintenance page edits the complete `state` JSON for each project. Existing
  records use revision checks to reject stale saves; deleting a record does not
  delete the migration project.
- Run backend migrations before opening the maintenance page.

### Online Business Case

- `/migration-dashboard/:id/business-case` is an online record, not a mandatory
  final-document upload. Four sections cover Intake, read-only Scope, calculated
  financials and Business Case-owned narrative. Existing final attachments remain
  downloadable; old uploads are not interpreted as populated online records.
  Use **Edit project details** in Project overview to edit Intake, then
  **Save project details** or **Cancel editing**. Saving also includes pending
  Business Case changes; cancelling discards only Intake edits. Reload, financial
  refresh and Print / Save PDF are grouped under **More actions**.
  Business owner can be selected by name or email from the same directory used
  by Stakeholder Registration; searches start after two characters. The selected
  display name remains the existing Intake text field and is saved only with the
  project details. Existing names remain unchanged until explicitly replaced or
  cleared; selecting an owner does not add them to the Project Team.
  The workspace uses MDS buttons, tags and notifications, with brand typography
  and design tokens for surfaces, borders, form controls and responsive layouts.
  The compact page header places actions beside the title and metadata below.
  The layout follows Migration Intake: a white full-width canvas, bold page title,
  icon navigation and rounded section cards with blue, cyan, green and orange
  accent rules. Semantic status colours retain their meaning.
  Intake editing uses controlled single-select and searchable MDS multi-select
  fields with the same region/area/country, function/product and destination
  mappings as Migration Intake. The canonical catalogue is the active data in
  `migration_intake_option`, initially seeded from
  `backend/api/data/intake_options.json` and managed by Super Admins. Parent
  changes retain dependent values for
  explicit review rather than silently deleting them. Unchanged legacy values
  remain saveable; changed selections must match the current catalogue and parents.
  Date order is validated server-side; migration type codes and area/country
  pairs are updated with their source fields. New custom destinations must first
  be approved at the Intake source; this editor does not replace that approval.
  Edit controls use a consistent medium MDS size and a two-column layout:
  Function/Products, Region/Areas and start/end dates share rows; rationale
  spans the full width. Function and multi-select dropdowns include search;
  short single-select lists remain unfiltered. Mobile uses one column.
  `business_case.saved_snapshot` stores the latest complete page capture.
  Every successful save, source refresh, submission or revision also appends
  the capture as `pageSnapshot` in `financial_history`, including project
  identity, Intake, Scope, narrative, financial inputs/results/rate basis,
  source versions and approval state at capture. Later source changes do not
  rewrite saved copies. Failed saves and version conflicts do not create copies.
  Both the business page and Admin editor expose read-only **Saved page snapshots**
  with version selection. Existing records keep an empty latest snapshot until
  their next successful save; old historical data is not presented as a complete
  capture. The normal business page continues showing live source data and its
  review warnings; snapshots are evidence, not an independent editable source.
- `business_case` stores draft details, one-time costs/adjustments, revisions,
  audit events and immutable calculation/source snapshots. Editing Intake here
  updates the original `migration_intake_submission` record. Scope-owned data
  stays in `scope_statement` and its job-level lines; out-of-scope and assumptions
  are maintained there, not in Business Case.
- Admin has separate Business Case and Business Case Cost Rates maintenance cards,
  controlled by the `business_case` and `cost_rates` Access Control permissions.
  Administration uses record forms, not the presentation page. The project
  requestor remains the only user allowed to formally submit.
- Maintain fully loaded **annual** costs by exact source country / destination
  GSC site, job level and target-start year in `business_case_cost_rate`. Each
  rate has a currency, version and USD-per-local-unit conversion factor (USD = 1).
  There are no seeded illustrative rates. Missing rates or sources block
  financial calculation and submission, but do not prevent saving a draft.
- Calculations use locked Scope final FTE, Decimal arithmetic and USD totals:
  current/future annual cost = sum(FTE x annual rate x USD conversion);
  gross and recurring benefit = current minus future; benefit percentage =
  gross/current; net first-year benefit = gross minus adjusted one-time cost;
  payback months = adjusted one-time cost/(gross/12). The first-year formula is
  full run-rate. Zero current cost has no percentage;
  non-positive benefit has no payback period. These cases display explanations.
- A nonzero manual adjustment requires a reason and never overwrites the baseline.
  Source, rate and financial histories retain the basis used at each save/refresh/
  submission. Calculation refresh preserves adjustments.
- **Budget Review** (MSP Hub → BPM, `/migration-success-partners/business-performance-management`; `/test1` redirects here)
  uses `GET /api/approval-cycle/queue/?scope=bpm`. BPM sees assigned products;
  super admins can inspect all projects without inheriting decision rights.
  Pipeline includes unfinished projects with intake FTE. Only active BPM steps
  can be approved. Batch confirmation submits one decision per project and stops
  at the first failure; earlier approvals remain recorded. Outside Budget requires
  an attached transfer email (.eml/.msg) or PDF up to 5 MB. No separate FBP or
  WPM decision is required.
  Apply migration **0094** before release. BPM, FBP and super admins can download
  evidence. PID updates use the project Approvals lease; uploading the three-column
  CSV only fills the form, and Submit is required to save.
- **Complete Artefact** validates submitted Scope, all locked FTE, financial readiness,
  business owner, dates and required narrative, then sends the project to BPM
  Budget Review. Area Head, PMO, FBP and WPM no longer receive new project
  approval tasks; their existing records are retained. The project Request
  Details page shows a horizontal MDS approval progress tracker directly below the project
  header, with links to the BPM workbench and the assigned ELT/GSC Head-1
  review in the Approvals panel. The read-only Project summary at the bottom of
  Request Details is collapsed by default and shows submitted Business Case figures,
  locked headcount, Opportunity Assessment processes and exceptions, and approval history.
  GSC Site and FPO Catalogue addition
  requests keep their separate workflows. With an Approvals edit
  lease the assigned Migration Manager or a Super Admin then selects an approach:
  GSC Head-1 first, ELT first (both must approve in order), or Manual Email
  Approval. Submitting an approval file (PDF, MSG, EML, JPG, PNG or DOCX,
  max 5 MB; migration 0095) replaces both online reviews without recording
  either signature. Selecting one approach previews the tracker and disables
  the alternatives. **Change selection** clears the draft before confirmation;
  the MDS confirmation dialog shows the selected approach before submission.
  Cancelling that dialog keeps the draft; confirming starts the selected approach
  and, for online review, puts the request
  in the first reviewer's Approval Inbox without sending email. Notifications
  after approval decisions are unchanged. Only the manager and Super Admin can
  download manual evidence. Before a PID request or external PID update, the
  Migration Manager or a Super Admin with the Approvals edit lease can cancel a
  confirmed approach, including one with final decisions or manual evidence.
  Final decisions are cleared for a new approach; cancelled decisions and
  evidence remain in the Approvals history. Existing PID drafts remain intact.
  Cancellation sends no email. PID completion remains mandatory for Secured.
  At the bottom of the Approvals panel, **PID Creation Requests** shows the
  selected GSC destination from Migration Intake and positions from locked
  Scope Statement Final FTE by job level, even before final approval. This request flow supports one
  destination site; requests are blocked when no site or several are selected.
  **Request PID Creation** opens Organisation Details, FTE Details and
  Review & Submit. Its dropdowns use MDS: Standard Customer is a searchable
  single-select from the reference list, while Nature of Business, Budgeted and
  Is Confidential are short single-selects without search. Organisation Level
  Unit 3 can be selected from MDS suggestions or entered manually; changing the
  customer clears the unit and refreshes the suggestions. The site, Migration
  Type, FTE count and job levels are read-only. Save Draft is available on all
  three steps and saves partial entries without a request number or advancing,
  including before final approval. Next and the step buttons require all
  Organisation Details fields except Additional Comments before FTE Details,
  and complete FTE rows with distinct New GSC PIDs before Review & Submit.
  FTE Details uses a wider, compact table and preloads every locked position;
  its searchable Country selector uses the Intake country catalogue for the
  project's areas and preserves existing Intake and draft country values.
  Add FTE Row is disabled at the approved FTE limit.
  Submission validates both steps again.
  Final approval and a current Business Case are required for Submit Request, which generates a
  WPM Pulse request number such as `REQ_MNL_RU014_190819` (`REQ`, destination
  GSC site code, two random letters plus three digits, and six random digits).
  Custom sites without a mapped code use their uppercased site name without
  spaces or punctuation. The number appears in the site row and opens the
  submitted details; existing request numbers are unchanged.
  **Update PID** opens a separate dialog. The manager, a Super Admin or the
  assigned BPM reviewer can save partial updates or record an external RTM
  number without a platform request. RTM is required only without a platform
  request. Super Admins can see both actions at every stage; with locked positions
  and an active edit session they can draft early, then submit and update after
  final approval. They cannot
  approve for others.
  No external RTM submission is made. Approvals
  becomes Secured only when every locked final position has a PID. Business
  Case approval remains independent of PID completion. Apply migration 0093
  before deploying the updated API.
  It does not create an alternative one-click approval path.
- Saving a draft persists it without locking or starting approval. Submitting
  automatically locks the page and starts approval. Only the assigned Migration
  Manager or a Super Admin may unlock with a reason; this retains prior approval
  evidence, resets the active approval chain and requires the requestor to
  resubmit. Submitted history cannot be deleted from the admin editor.
  Relevant upstream changes leave the page locked and flag it Needs review,
  blocking further approval until unlocked, reviewed and resubmitted. Optimistic source and
  record versions reject stale saves. Scope can be unlocked with a reason before
  FTE changes.
  Changes to Intake scope inputs (function/process, locations or target dates)
  also flag a locked Scope for review and re-locking.
- Current financials require one source country and one destination GSC. Multiple
  locations are blocked explicitly until a per-location FTE allocation model is
  defined; no equal split or first-location assumption is made. Opportunity
  Assessment does not currently have an independent formal approval record.
- Project Phases and Gantt use the same Scope completion status: no entered
  data is Not started, entered but unlocked is In progress, and a fully locked
  page is Secured. Intake review warnings remain separate from this status.
- Business Case completion is Not started without entered case data, In progress
  with entered unlocked data, and Secured when submitted and locked. A locked
  case needing review stays Secured with a separate Needs review warning;
  approval remains blocked and Charter still requires current full approval.
- Access Control Super Admins have all attribute-table permissions and can
  manage other requestors' Opportunity Assessments and stakeholder assignments.
  Locked stakeholder roles must still be unlocked before editing in Stakeholder
  Registration, except for the Portfolio Overview manager update described below. Submitted
  Scope Statements require an unlock reason; Business Cases require an authorised
  unlock with a reason. Business Case resubmission remains requestor-only and approval
  decisions remain restricted to configured approvers.
- Scope Statement and Stakeholder Registration each provide a **Permissions &
  editing rules** dialog in their header. The guides explain page access,
  locking, revision or assignment rules and dashboard completion. Stakeholder
  assigner rules and the current user's assignment permissions are displayed
  from the API; the guides do not change permissions or project data.
- Stakeholder Registration is viewable by signed-in users; only saved, assigned
  Migration Managers, WPM Focals and Super Admins can edit it. A saved Migration
  Manager assignment can reference the Migration Team directory directly; no
  duplicate Project Team entry is needed. Directory membership alone does not
  grant edit access. In Stakeholder Registration, saved project Migration
  Managers and Super Admins may edit all roles, including Migration Manager,
  without holding a designated assigner role. Page and role locks and candidate
  eligibility still apply. Other editors retain the designated-assigner rules.
  Editors can search
  the people directory by name or email to assign a Migration Manager, even
  if the person is not a Migration Team Manager. The assignment applies only
  to the project. Save drafts or lock assignments from the role editor.
  Save and lock sends only the selected role and its new team members in a
  single request; other role assignments are unchanged. After
  every role is locked, an assigned Migration Manager or Super Admin can select
  **Complete Artefact** to lock the page and mark it Secured in Project Phases
  and Gantt.
  At intake, non-empty WPM Focals defaults are automatically locked and
  logged by System. Empty defaults remain unlocked. Explicit unlocks are
  respected; subsequent changes use Save and lock.
  Optional roles can be assigned or marked Not applicable before locking.
  The header counts filled roles across all cards (N/A is not filled).
  Assignment progress counts required roles only. Only an assigned Migration
  Manager or Super Admin can unlock the whole page, either directly or by
  unlocking a required role. Existing page locks are not changed.
- Portfolio Overview shows the effective Migration Manager assignment from
  Stakeholder Registration, including Migration Team defaults before the
  registration is saved. The Projects tab summarizes portfolio health and
  migration scope, ranks managers by assigned project scope, and provides
  project search and region, phase and RAG filters. The Manager Workload tab
  provides manager and project search, region, product, phase and RAG filters;
  per-manager project details; and project-count, phase, region, product, RAG,
  progress and target-date breakdowns.
  Portfolio Progress is the share of the 24 Project Phases (Toll Gates)
  artefacts that are Secured; Phase and RAG match the Project Health Status
  current phase and its Health (Off Track = Delayed, Not Planned without a
  Gantt plan). Project Phases reads the same per-project status from
  `GET /api/migration-dashboard/projects/<id>/progress/`.
  Migration-scope FTE is not a measure of manager effort or capacity; shared
  projects count against every assigned manager. WPM Focals default to My
  Projects (requestor, assigned focal or assigned manager), with an All Projects view.
  An effective WPM Focal or Super Admin can change managers in the table;
  changes update Stakeholder Registration, creating it from the displayed
  defaults when needed, retain existing role and page locks, and are recorded
  in its audit log. Stale edits are rejected.
- Export uses the browser's Print / Save as PDF for the online view. No new
  package or Word/PPT export service is required. Apply backend migrations before
  opening the new pages.
- Stakeholder Registration's **Export** downloads an Excel workbook
  (`<Migration Request ID>-stakeholders.xlsx`) with Overview, Stakeholder Roles,
  Project Team, MSP Focals and the complete Change Log. Multiple assigned people
  get separate rows; unassigned and not-applicable roles are retained, together
  with contact information, notes and lock metadata. The export reflects current
  page data, including local draft roster changes, without saving or changing
  locks. Unsaved role-drawer selections must first be saved to appear on the page
  and in the export.

> Use **port 3002** as the development frontend entry point. The backend serves APIs only; Vite proxies `/api` to `http://127.0.0.1:8001` by default.
> To develop against the **production** backend instead, override the target rather than starting a second server:
>
> ```powershell
> $env:VITE_API_TARGET = 'http://127.0.0.1:8000'; npm run dev
> ```

### 4. Verify the backend

In CMD:

```cmd
curl http://127.0.0.1:8001/api/health/
```

Expected response (JSON): `{"status":"ok"}`

### 5. Other frontend commands

```cmd
cd /d "c:\fcous\AE WPM Demo\frontend"

REM Production build (output to frontend/dist/)
npm run build

REM Preview the production build locally
npm run preview
```

---

## Port policy

Development and production are deliberately kept on **separate ports** on the
application server `SCRBAEXDEFRM249`. Never run both on the same one. Its
production database is hosted separately on SQL Server `SCRBAEXDEFRM259`.

| Port | Owner | Process | Database |
|------|-------|---------|----------|
| `127.0.0.1:8000` | **production** | Windows service **AE_WPM** (NSSM → Waitress), runs as `LocalSystem` | MSSQL `WPM Project` on `SCRBAEXDEFRM259` (`DJANGO_DB_ENGINE=mssql`) |
| `127.0.0.1:8001` | **development** | your own `manage.py runserver` | SQLite `backend/db.sqlite3` |
| `127.0.0.1:3002` | **development** | Vite dev server (`npm run dev`) | proxies `/api` → 8001 by default |
| `0.0.0.0:80` | **production** | Windows service **AE_Front_All** (Apache), serves `frontend/dist` and proxies `/api` → 8000 | — |

### Why this matters

Windows allows a second process to bind an address that is **already being
listened on** — `runserver` starts with no error at all and both processes stay
in `LISTENING`. New connections then go to whichever process bound last, so
requests are split unpredictably between two backends that run different code
against different databases. The symptoms look like "my code changes do
nothing" and "the data keeps coming and going".

Note also that **stopping Apache does not stop the backend**: `AE_Front_All` and
`AE_WPM` are independent services, so `Stop-Service AE_Front_All` leaves the
Waitress process holding 8000.

### What protects you

- `backend/manage.py` defaults `runserver` to `127.0.0.1:8001` and **exits with
  an error** if the target port is already listening.
- `frontend/vite.config.js` starts the dev frontend on `127.0.0.1:3002`, proxies
  `/api` to `127.0.0.1:8001` by default, and logs `[vite] /api -> ...` on startup
  so the target is never a guess.

### Developing against the production backend

Do **not** start a second server on 8000. Repoint the frontend instead:

```powershell
cd E:\AE_WPM_Demo\frontend
$env:VITE_API_TARGET = 'http://127.0.0.1:8000'
npm run dev
```

### Checking the current state

```powershell
Get-Service AE_Front_All, AE_WPM
Get-NetTCPConnection -LocalPort 3002, 8000, 8001 -State Listen |
  ForEach-Object { Get-CimInstance Win32_Process -Filter "ProcessId=$($_.OwningProcess)" } |
  Select-Object ProcessId, CommandLine
```

Each port must show **at most one** owner.

Full deployment details: [`E:\Apps\DEPLOYMENT.md`](../Apps/DEPLOYMENT.md).

---

## Application URLs

When running locally with the default dev setup (`npm run dev` + `python manage.py runserver`), use these addresses:

| Service | Base URL | Notes |
|---------|----------|-------|
| **Frontend (dev main entry)** | http://localhost:3002 | Open this in your browser for local development |
| **Backend API (dev)** | http://127.0.0.1:8001 | API only — not the UI; `runserver` + SQLite |
| **Backend API (production service)** | http://127.0.0.1:8000 | Windows service **AE_WPM**, Waitress + MSSQL — never bind this port yourself |

The global `mc-top-bar` header links to the main pages. All local frontend routes below are relative to `http://localhost:3002`.

### Frontend pages

| Page | URL | Description |
|------|-----|-------------|
| **Welcome** | http://localhost:3002/ | Landing page with tool cards and entry to the Project Attributes Database |
| **Migration Intake** | http://localhost:3002/migration-intake | Submit a new migration request and capture intake details |
| **Migration Dashboard** | http://localhost:3002/migration-dashboard | Bowlers reports saved onboarding totals. Project Health Status counts every platform project in one phase. Plan requires KPI definitions. Monitor & Control requires saved results for every KPI week (including Hypercare extensions) and full Safety & Resilience sign-off before Close & Realise Value. Safety sign-off does not block Initiate. Once Lessons Learnt is submitted and Decisions & Agreements is confirmed, the project stays in phase 5 and its Health shows Completed. Executive Overview is coming soon. Open a report directly with `?report=health` |
| **Approvals** | http://localhost:3002/approvals | Leadership approvals view |
| **Project Dashboard (Portfolio)** | http://localhost:3002/project-dashboard | Project portfolio table and Manager Workload. Any `/project-dashboard/:section` URL redirects here |
| **Toll Gates** | http://localhost:3002/toll-gates?project=:id | Per-project lifecycle hub; `/migration-dashboard/:id` redirects here |
| **Project workspaces** | http://localhost:3002/migration-dashboard/:id/:page | `:page` is one of `stakeholder-registration`, `opportunity-assessment`, `scope-statement`, `business-case`, `project-charter`, `resources`, `access-enablement`, `business-impact-analysis`, `people-consultation-compliance`, `baseline-kpis`, `lessons-learnt`, `bau-controls`, `gantt`. Opened from Toll Gates; the top-bar back link returns to Toll Gates (or to Health when opened from Health) |
| **Resources** | http://localhost:3002/resources | Cross-project resources view |
| **Migration Chatbot** | http://localhost:3002/migration-chatbot | Guided Q&A and migration support chatbot demo |
| **Approval Cycle** | http://localhost:3002/approval-cycle | Approval requests; final trays at `/approval-cycle/gsc-head-1` and `/approval-cycle/elt`, review at `/approval-cycle/review/:migrationRequestId/:role` |
| **Migration Success Partners** | http://localhost:3002/migration-success-partners | Partners hub with `learning-development`, `learning-development/:id`, `talent-acquisition` and `business-performance-management` sub-pages |
| **Project Attributes** | http://localhost:3002/project-attributes | Hub for the admin tables below; requires access to at least one table |
| **User Name List** | http://localhost:3002/user-name-list | Select **Add** beside Search to enter a new name and email without searching first. Select **Save** to persist the record. |

Admin tables (each requires the matching Access Control permission): `/fpo-mapping`, `/product-ownership`, `/gsc-site-mapping`, `/service-catalogue`, `/working-hours`, `/migration-intake-submissions`, `/migration-intake-options` (Super Admin only), `/approval-workflow`, `/input-for-approval`, `/project-gantt-attributes`, `/bpm-rofo`, `/bpm-actual`, `/attributes-access-control`, `/scope-statements-database`, `/stakeholder-registrations-database`, `/project-charters-database`, `/business-cases-database`, `/cost-rates-database`, `/user-name-list`, `/migration-team`, `/lessons-learnt-database`, `/bau-controls-database`, `/baseline-kpis-database`.

Migration [0096](./backend/api/migrations/0096_remove_executive_summary_note.py) drops the old Executive Summary notes table and its data when applied. Export any notes that need to be retained before running it on a shared database.

Bowlers reuses the Intake Form's Product and Region/Area options and drills down from Product → Region → Area → Project → Resources Cohort. The read-only `/api/migration-dashboard/bowlers/?year=YYYY` endpoint returns platform-wide project and cohort totals to signed-in viewers. The dashboard defaults to the current year and applies its top filters. **Onboarding** counts each Execution position as 1 FTE independently in its Planned DOJ month and Actual DOJ month. Missing or invalid dates contribute nothing to the corresponding metric. Scope access, locked FTE, hiring status and APMM ID do not affect these counts.

**HyperCare Exit** uses Gantt → Monitor & Control → Baseline & KPIs → Hypercare performance closed. Count all Execution positions in the cohort once in the saved Planned End month (Sunday for week selection) and independently in the Gantt Actual month, when the last KPI closes after setup submission. Missing dates do not count.

**Area PID** has one **Deletion** row: each saved Resources Area row with nonblank Area PID and Area APMM ID counts as 1 FTE in its valid Release Date month. Region, Area and Country are not required. Rows without a cohort are shown as Unassigned cohort. Projects with multiple legacy products or areas are counted once under Multiple products or Multiple areas rather than duplicated.

The table header stays visible while scrolling. Open **Calculation rules** in the Bowlers heading for KPI sources, counting, totals and RAG rules. Reporting month highlights the selected column and limits YTD, monthly Actuals and status colors. Later Planned and Deletion values remain visible in muted text. Full Year always totals all twelve months. The RAG filter evaluates Onboarding YTD by cohort. Region narrows Area options, and selecting an Area first selects its unique Region. All regions clears both filters.

On Project Health Status, open **Calculation rules** in the report heading for the five lifecycle requirements, the phase percentage formula, the RAG thresholds, and guidance on the timeline and risk details. The Area filter follows the selected Region and clears an Area that does not belong to the new Region.

**Project Health Overview** lists every platform project that matches the top filters, sorted Delayed → At Risk → On Track → Completed → Not Planned. The Jan–Dec timeline uses the current year by default; switch **Timeline year** when Gantt plans extend to other years. A single project bar spans the earliest Gantt stage Planned Start through the latest Planned End, clipped to the selected year. The five equal segments show stage order and health, not individual stage dates. A diamond identifies the Current Phase. Projects without planned dates have no bar.

The Health column and RAG tiles use the Current Phase status unless the project is Completed. A stage is Completed when every Gantt item is complete, Delayed after its Planned End, At Risk with 7 days or fewer left (`WPM_HEALTH_AT_RISK_DAYS`), On Track with more time left, and Not Planned without a Planned End. Click the **Health** badge to open all stages in the right sidebar (Current Phase first), or a timeline segment for one stage. Expand a stage to see Gantt items grouped by artefact, milestone and cohort (or Project level), with planned dates, actual completion if recorded, and the schedule reason. Select **Open risks only** to hide other items. For a local Vite demo, append `&healthDemo=1` to `/migration-dashboard?report=health`; the sample projects do not call the Health API or write to the database.

#### Scope Statement workspace

The Scope Statement uses the selected intake project's numeric ID in its URL and
displays its Migration Request ID, project name and original ambition FTE. Its
visual layout follows Toll Gates: a project summary, five FTE indicators, a
headcount agreement table, and paired exception / scope narrative panels.

JL1–JL4 Migratable FTE and Final agreement values are manually maintained as
whole numbers. Exception FTE is calculated from Opportunity Assessment tasks
marked No. The headcount agreement has one shared **Attachement** upload and
download list (PDF, DOCX, MSG or XLSX, up to 20 MB per file). Existing job-level
files are retained and linked to their statement by migration 0052.

**Permissions & editing rules** is the first control in the page header.
**Save draft** saves incomplete input without locking. GSC Leaders and Area
POCs whose assignments are locked in Stakeholder Registration can edit Scope
details, upload attachments, and use **Complete Artefact** or **Unlock**.
Only Super Admins can enter and confirm the top-level Migratable FTE; being a
Super Admin does not by itself grant access to the other edit or lock actions.
The top bar lists outstanding completion requirements. **Complete Artefact**
saves the current changes and requires complete JL1–JL4 values and manually
confirmed Migratable FTE. Assumptions and attachments are optional. Completion
locks editable fields and uploads; downloads remain available. **Unlock**
requires a reason and preserves values and files. Existing
partially locked statements can be unlocked in one action. Existing submitted
and locked statements remain locked with their history intact. Unlocking Scope
can flag a submitted Business Case for review. A changed Intake can require
Scope review without changing the page lock; unlock, review and select
**Complete Artefact** again.
The top bar warns if Opportunity Assessment is not locked; this does not block
Scope, and its displayed OA totals continue to follow the current OA data.
Save/upload errors remain inline without hiding the form.

**Migratable FTE** is an independent manual Scope total, initially prefilled from
the JL final agreement total, not an automatically authoritative aggregate.
The user must explicitly confirm it; editing its value clears confirmation.
Drafts may be saved before confirmation, but **Complete Artefact** requires it.
The saved manual value is never replaced by subsequent JL changes. Reconciliation
uses this manual total plus exceptions against Intake ambition. Business Case and
Charter read the confirmed manual total from Scope; new Business Case snapshots
include its value and confirmation state. Final FTE by JL remains the cost model
and final delivery commitment basis. Changing either the manual
value or its confirmation invalidates the Business Case source version and
triggers the existing review workflow. Existing records are not auto-confirmed
or backfilled; untouched historical approvals and saved snapshots stay intact.

### Initiate: Business Impact Analysis / BCP questionnaire

- Toll Gates links **Business Impact Analysis** to
  `/migration-dashboard/:id/business-impact-analysis`. The page implements the
  ten-question BCP / Business Resilience questionnaire from design slides 40-43.
  Drafts, source snapshots, review identities and complete change history are
  persisted in `business_impact_analysis` (migration `0055`).
- One questionnaire is generated per distinct L1 / L2 / L3 process in the project's
  Opportunity Assessment / Task details. L4 / task names are shown as activities.
  Intake and Scope currently contain free text, not a structured process list:
  if there are no L3 processes, one clearly labelled project-wide questionnaire
  uses the Intake function. Define L3 processes in Task details to split coverage.
  Removed process records are retained, never counted towards current readiness.
- Blue source fields are read-only: Intake products, region / area and target
  GSC sites; Task details process hierarchy; Scope text and fully
  locked **Final FTE**. Final FTE is explicitly a project total, not a fabricated
  per-process allocation and not the manual Migratable FTE. UTC operating windows
  support overnight shifts. Q1 automatically derives "None - new process" in Q7.
- Requestor, locked WPM Focals, Area POC / Area SME and BIA administrators can
  prepare drafts. Other registered team members can view. All ten questions must
  be answered before submitting; use `None` for no language dependency or no
  additional BCP information. Unsubmitted Scope prevents submission, not drafting.
  Yes / Maybe in Q8 creates a mandatory second-site attention flag. Every flag
  and mitigation requires an owner email and target date; flagged questionnaires
  also require at least one mitigation action.
- Submission freezes answers for joint review by **Migration** (locked WPM
  Focals), **Area** (locked Area POC / SME), **Execution** (locked GSC Leaders /
  Head-1) and **Business Resilience** (a new optional Stakeholder Registration
  role). Only the assigned role's user or a BIA administrator can record its
  review. Administrators cannot invent missing assignments, and reviews on behalf
  of an assigned role are visibly marked and audited. Review actor/time are
  server-generated. All four reviews are required for final sign-off by Area,
  Execution or a BIA administrator.
- Only the assigned **Migration Manager** or a Platform **Super Admin** can
  **Unlock** a submitted / signed-off questionnaire (button before Export Excel).
  A reason is required; unlocking returns the process to draft and clears current
  reviews while preserving history. Changes to
  Intake source fields, Scope, process coverage or reviewer assignments invalidate
  existing reviews/sign-off. GET shows current source data without writing;
  the next mutation logs old/new source snapshots and invalidates affected reviews.
  Only all active processes signed off against the current source are **Secured**
  in Toll Gates. This evidence does not automatically approve a project or trigger
  go-live. Open mitigation actions remain visible; sign-off does not close them.
- The dedicated **Business Impact Analysis** Access Control permission is wired
  to the permission editor and Super Admin. Excel export includes all active
  questionnaires, flags, mitigations, joint reviews and full audit snapshots,
  including archived processes. Export does not save, approve or send email.

### Initiate: Resources and Access & Enablement

- Project pages use the reminder icon beside the top-bar back link for
  page-wide blockers, source changes and lock guidance. Open it to see the
  current requirements and, where available, a link to the related artefact.
  The icon disappears when there is no reminder; messages update as the page
  state changes and are cleared when leaving the page. Errors, operation
  results, field validation and contextual guidance remain beside the relevant
  operation. Reminders do not alter permissions, saves or submission rules.
- On Resources, the reminder explains missing confirmation requirements,
  permissions, Scope changes and the locked state. It may link to Scope;
  after confirmation it identifies who can help with an unlock. Other Initiate
  artefacts use the same presentation for their own applicable requirements.
  Resource positions start in a **Default Cohort**, which is available for Gantt
  planning before Resources or Execution is confirmed. Saving the first custom
  cohort in **Resources → Execution** replaces the default and leaves unselected
  positions unassigned. Gantt shows saved custom cohorts on refresh. New rows
  inherit default owners and notes, but not planned or actual dates. Execution
  completion still records the Actual date. Confirming Resources requires at
  least one cohort (the default counts).
  Approval and Gantt reminders reached from Project Phases are scoped to that
  navigation context; their existing contextual messages remain available.
- Plan, Execute, Monitor & Control, and Close & Realise Value reuse these
  reminders for shared artefacts. Knowledge Transfer shows edit-permission and
  local-draft guidance; Baseline & KPIs highlights missing sources and relevant
  edit-session restrictions; Lessons Learnt shows required details or an
  existing submission; BAU Controls lists the fields and acceptances still needed
  before Complete Artefact. Edit-session controls, draft-import actions,
  field validation and operation results remain on their respective pages.
- Toll Gates links **Resources** to `/migration-dashboard/:id/resources` and
  **Access & Enablement Requirements** to `/migration-dashboard/:id/access-enablement`.
  The Resources portfolio at `/resources` shows accessible projects, product /
  region / area / approval filters, approved versus pipeline capacity and Excel
  export. Approval comes from the current online Business Case or a completed
  legacy approval chain; capacity is available only from submitted, fully locked
  Scope Final FTE. No sample positions or population are auto-created.
- Resources has shared **Execution**, **Area** and **HR / TAA** views backed by
  `project_resources`. One row represents one FTE. Execution owns site, hiring
  type, language and PID details; HR updates requisition, hiring status, remarks,
  DOJ and APMM ID in the same record. Planned DOJ is read-only for every hiring type:
  it follows the cohort's saved Gantt Plan → Resources / FTE → HR/TAA: Resources mobilization
  end date (project plan for No cohorts required), or stays blank without a plan.
  Efficiency has no requisition; Actual DOJ means onboarding onto the project, and the deleted PID is
  required before final confirmation.
- Area groups the same FTE rows by their Execution cohorts, with unassigned
  positions still visible. Switching views does not copy or reset Area details.
- Every saved Resources row needs a GSC PID of one letter plus exactly 8 digits
  (for example `P60068789`). Creating a cohort saves the whole table, so the
  cohort builder lists any blockers (name, selection, invalid GSC PIDs) first.
- Area PIDs can be submitted separately and are then immutable until reopened
  with a reason. Final Resources confirmation requires a row count matching Scope
  and complete Area / onboarding details. Confirmation freezes all views;
  reopening requires a reason. A subsequent Scope change to its status, review
  flag, population or per-JL Final FTE removes Secured status and shows **Needs
  review** in Project Phases until reviewed and reconfirmed. Unlocking and
  re-completing Scope with the same population / FTE does not (the Scope revision
  is not part of the Resources / Access & Enablement source version).
- Resources Excel export includes all positions, Area data, HR / TAA data and
  audit history. Import accepts the exported **Execution** sheet, upserts by
  Position ID and imports only Execution-owned columns. It preserves saved Area
  and HR fields and stages changes locally until Save; it does not delete omitted
  positions. File limit: 5 MB; project limit: 1,000 positions.
- Access & Enablement is persisted in `access_enablement`. Systems are selected
  from a versioned initial catalogue in `api/services/project_artefacts.py`.
  The Other entry must be identified in access / licence type. This is a
  readiness register, not an access-provisioning or licence-purchasing service.
  Users needed defaults to locked population and remains editable. Overall
  access is Yes only when at least one system exists and every system is secured.
- Each unsecured system requires a barrier type, owner email, valid target date
  and description of up to 500 characters. Saved barriers cannot be deleted:
  securing or removing the system resolves them and preserves history. Overdue
  open barriers are highlighted. Five standard IT items (laptop, headset,
  monitor, VPN, MFA) use Scope population as required quantity. All must match
  before IT confirmation. Changing quantities or Scope invalidates confirmation.
  Complete Artefact requires all access secured and explicit IT confirmation; the confirmed
  record freezes. Only the assigned Migration Manager or a Platform Super Admin
  can unlock it (Unlock, before Export) with a reason; unlocking returns it to
  draft and clears the IT confirmation.
- Read access: Requestor, project roster members, or the relevant artefact
  administrator. Requestor / locked WPM Focal can edit Resources and system /
  barrier records and submit. A locked Area POC can update and submit Area
  details. Locked GSC Leaders / GSC Head-1 can update and confirm IT readiness.
  **Resources** and **Access & Enablement** Access Control permissions grant
  administration of their respective artefacts; Super Admin includes both.
  HR / TAA updates use the Resources administrator / project-lead permission in
  this first version, since the current stakeholder registry has no HR role.
- Both pages support draft save, revision + Scope-version conflict detection,
  unsaved-change protection, Excel export and auditable old/new snapshots.
  Toll Gates shows confirmed, current records as Secured; saved drafts and
  source-invalidated records remain In progress.
- Reminder links explicitly compose email drafts; they do not claim delivery.
  For automated overdue barrier reminders, configure the existing Django email
  backend and schedule the following command daily (it is not scheduled by the
  app). Successful sends are audited and deduplicated per barrier per day;
  failures are explicit and retryable. No production emails are sent by tests.

  ```powershell
  Set-Location backend
  ..\.venv\Scripts\python.exe manage.py notify_enablement_barriers
  ```

- Apply migration `0054_resources_access_enablement` before using these pages.
  People Consultation & Compliance and Business Impact Analysis are unchanged.

### Redirects

| From | To |
|------|-----|
| `/welcome`, `/welcome-photo-demo`, `/welcome2`, `/future-service-model`, `/final-ci-review` | `/` (hidden pages) |
| `/project-dashboard/:section` | `/project-dashboard` |
| `/migration-dashboard/:id` | `/toll-gates?project=:id` |
| `/test1` | `/migration-success-partners/business-performance-management` |

### Backend API

| Method | URL | View module | Status |
|--------|-----|-------------|--------|
| GET | http://127.0.0.1:8001/api/health/ | `api/views/health.py` → `health()` | **Live** |

> In development, the frontend proxies `/api/*` to the backend (see `frontend/vite.config.js`). You can also call endpoints directly on port 8001.

Most page content is still driven by mock data under `frontend/src/data/`. Feature API routes are scaffolded but not yet implemented — see **Backend architecture** below.

---

## Backend architecture

The API is split by **frontend feature area**. Each page has a matching pair of files under `backend/api/`:

| Frontend page | Frontend route | View module | Route module | API prefix |
|---------------|----------------|-------------|--------------|------------|
| Welcome | `/` | — | — | (no API yet) |
| Future Service Model (page hidden; route redirects to `/`) | — | `views/future_service_model.py` | `routes/future_service_model.py` | `/api/future-service-model/` |
| Migration Intake | `/migration-intake` | `views/migration_intake.py` | `routes/migration_intake.py` | `/api/migration-intake/` |
| Migration project and Bowler APIs | Used by project workspaces and the Bowlers report | `views/migration_dashboard.py`, `views/leadership_bowlers.py`, and project-specific views | `routes/migration_dashboard.py` | `/api/migration-dashboard/` |
| Project Dashboard | `/project-dashboard` | `views/project_dashboard.py` | `routes/project_dashboard.py` | `/api/project-dashboard/` |
| Migration Chatbot | `/migration-chatbot` | `views/migration_chatbot.py` | `routes/migration_chatbot.py` | `/api/migration-chatbot/` |
| System | — | `views/health.py` | `routes/health.py` | `/api/health/` |

### How routing is wired

```
config/urls.py          →  path("api/", include("api.urls"))
api/urls.py             →  path("health/", include("api.routes.health")), …
api/routes/health.py    →  path("", health)           →  GET /api/health/
api/views/health.py     →  def health(request): …
```

### How to add a new endpoint

1. **Write the view** in the matching `backend/api/views/<feature>.py` file.
2. **Register the URL** in `backend/api/routes/<feature>.py` (uncomment or add a `path(...)`).
3. **Call it from the frontend** in the matching `frontend/src/views/<Page>.vue` (via `axios` to `/api/...`).
4. Optionally add models in `backend/api/models.py` and serializers later.

Example — add `GET /api/migration-dashboard/summary/`:

```python
# backend/api/views/migration_dashboard.py
@api_view(["GET"])
def migration_summary(request):
    return Response({...})
```

```python
# backend/api/routes/migration_dashboard.py
from api.views.migration_dashboard import migration_summary

urlpatterns = [
    path("summary/", migration_summary, name="migration-dashboard-summary"),
]
```

### Where to look (quick reference)

| What you need | File |
|---------------|------|
| Frontend URL → page component | `frontend/src/router/index.js` |
| Page UI | `frontend/src/views/*.vue` |
| Mock / static data (current) | `frontend/src/data/mockData.js`, `serviceModelData.js` |
| All API mounts | `backend/api/urls.py` |
| Per-feature URL patterns | `backend/api/routes/*.py` |
| Per-feature view functions | `backend/api/views/*.py` |
| Django project entry | `backend/config/urls.py` |

---

## Troubleshooting (Windows)

### 1. `cd` does not change drive or folder

Use `cd /d` to switch drives and directories in CMD:

```cmd
cd /d "c:\fcous\AE WPM Demo\frontend"
```

### 2. Path contains spaces

Wrap the path in quotes:

```cmd
cd /d "c:\fcous\AE WPM Demo\frontend"
```

### 3. 404 or Django page when visiting the backend port

Open the local dev app at **http://localhost:3002**, not the backend port. The backend is API-only.

### 4. `runserver` refuses to start: "already being listened on"

This is the guard in `backend/manage.py` doing its job — something already owns
that port, and Windows would otherwise let `runserver` bind it silently. Find
the owner:

```powershell
Get-NetTCPConnection -LocalPort 8001 -State Listen |
  ForEach-Object { Get-CimInstance Win32_Process -Filter "ProcessId=$($_.OwningProcess)" } |
  Select-Object ProcessId, CommandLine
```

Usually it is a `runserver` you forgot to close. Stop it, or start this one on
another free port: `python manage.py runserver 8002`.

If the owner is the **AE_WPM** service on 8000, do not stop it and do not bind
8000 — point the frontend at it with `VITE_API_TARGET` instead (see **Port
policy**).

- Frontend on a different port: `npm run dev -- --port 3003` (also update `CORS_ALLOWED_ORIGINS` in `backend/config/settings.py`)

### 5. `npm install` fails (MDS packages not found)

Confirm you are logged into the corporate npm registry, or contact your team for `@maersk-global/*` package access.

### 6. Python dependency install fails

Check your Python version and recreate the virtual environment:

```cmd
python --version
cd /d "c:\fcous\AE WPM Demo"
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
```

---

## Tech stack summary

| Layer | Stack |
|-------|-------|
| Frontend | Vue 3, Vite 5, Vue Router, MDS Components |
| Backend | Django 5.2, Django REST Framework, SQLite |
| Dev ports | Frontend `3002`, Backend `8001` (production service owns `8000`) |
