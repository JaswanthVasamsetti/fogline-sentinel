# Winter Hacks preparation — current status

**Local verification:** Backend tests passed 56/56 using Python 3.11.9, including 3/3 HTTP API adapter tests. Frontend tests were previously reported as 9/9 passed. TypeScript and Vite production builds passed with both a placeholder API base and the default local base. The placeholder appeared in the generated bundle. Provider and DynamoDB tests use doubles; no hosted behavior was verified.

**Packaging:** `build/fogline-lambda.zip` was successfully created and ZIP integrity passed. The archive contains 2,667 files, 14,268,418 bytes compressed and 20,262,772 bytes uncompressed. `lambda_entry.py`, `app.py`, `persistence.py`, and `dynamodb_repository.py` are present. No `.so`, `.pyd`, or `.dll` files were found. The handler is `lambda_entry.handler`. Python 3.12 is the proposed Lambda runtime; compatibility with that runtime has not been directly verified. The local interpreter was Python 3.11.9.

The earlier PyPI DNS failure was historical and is superseded by the successful package creation and ZIP checks above.

**Deployment:** No infrastructure template exists and no AWS resources have been deployed. Infrastructure preparation, validation, deployment approval and hosted smoke tests remain outstanding. Hosted behavior and access controls remain unverified. See [DEPLOYMENT.md](DEPLOYMENT.md) and the [submission draft](WINTER_HACKS_SUBMISSION.md).

The historical records below describe earlier milestones and may contain superseded status statements.

---

# FogLine Sentinel — Project Status

**Status date:** 2026-12-18
**Project root:** `C:\Users\jaswa\OneDrive\Documents\Codex\2026-12-17\fogline-sentinel`
**Git:** This folder is not a Git repository (`.git` is absent); no Git status or history is available.

## Purpose and problem

FogLine Sentinel is a demonstration environmental risk monitoring and inspection-prioritization system for electricity transmission assets in Northern India. Its primary user is a transmission maintenance coordinator. It combines weather context and synthetic asset-condition factors into an explainable ranked worklist. It is not a validated flashover probability system or an automatic grid-control system.

## Actual architecture and files

```text
fogline-sentinel/
├── AGENTS.md                         # project working rules
├── README.md                         # setup, modes, limitations
├── .gitignore
├── docs/
│   ├── PROJECT_STATUS.md
│   └── IMPLEMENTATION_PLAN.md
├── backend/
│   ├── __init__.py
│   ├── app.py                         # domain logic, Lambda handler, providers
│   ├── local_server.py                # local HTTP adapter, port 8000
│   └── tests/test_app.py              # unittest suite and mocked HTTP-route checks
└── frontend/
    ├── index.html
    ├── package.json                   # npm scripts and dependencies
    ├── package-lock.json
    ├── tsconfig.json
    ├── vite.config.ts                  # /api proxy to localhost:8000
    └── src/
        ├── App.tsx                     # dashboard and interactions
        ├── env.d.ts
        ├── main.tsx
        └── style.css
```

`frontend/tsconfig.tsbuildinfo` is generated build output. No AWS infrastructure definitions are present.

## Technology stack in source

- Frontend: React, Vite, TypeScript; npm scripts `dev`, `build`, `test` (`vitest run`).
- Backend: Python standard library, Lambda-compatible `lambda_handler`, and `HTTPServer` local adapter.
- Planned production services: API Gateway, Lambda, DynamoDB, and S3. They are not configured or deployed in this workspace.
- Live weather provider: Python `urllib` calls Open-Meteo Forecast API; no API key is configured.
- Local persistence: SQLite stores current assignments, events and processed requests. Hosted persistence remains pending.

## Implemented features and evidence

- Dashboard cards, illustrative asset network plot, asset ranking/details, factor explanations, alerts, assignment form, and synthetic maintenance history are present in `frontend/src/App.tsx`.
- `backend/app.py` defines four illustrative Northern India assets and deterministic `normal`, `elevated-risk`, and `unavailable` scenarios. These coordinates and records are synthetic, not survey data.
- `OpenMeteoProvider` requests current temperature, relative humidity, and wind speed for each existing asset coordinate using Celsius, km/h, and `Asia/Kolkata`; timeout is four seconds per coordinate. The response marks weather as model estimates and distinguishes model time from retrieval time.
- Live air-quality/PM2.5 is not requested. PM2.5 exists only in the synthetic scenario response.
- The local adapter parses query parameters and calls `lambda_handler`. Source routes are `GET /api/dashboard`, `GET /api/assets/{id}`, `GET /api/events`, and `POST /api/assignments`.
- Current code’s live mode calls the Open-Meteo provider. On provider failure it returns the selected scenario with `provenance: synthetic_fallback`, `provider_unavailable` and `fallback` quality flags, `attempted_provider`, `provider_status`, `fallback_source`, `fallback_reason`, and the attempted provider response.
- Current tests include an actual temporary HTTP server around `local_server.Handler`; provider success/failure are mocked. These tests prove local routing and code-path behavior, not real Open-Meteo availability.
- Risk scoring uses weighted factors and category boundaries documented below.

## Current API, data and risk model

### API

| Method and route | Behavior in source |
|---|---|
| `GET /api/dashboard?mode=synthetic|live&scenario=normal|elevated-risk|unavailable` | Dashboard, data source/provenance, ranked assets, alerts, and current in-memory events. Default mode is synthetic. |
| `GET /api/assets/{id}` | Returns a matching asset with risk calculation, or 404. |
| `GET /api/events` | Returns recent in-memory assignment records; it is not a durable alert/event store. |
| `POST /api/assignments` | Validates asset ID and nonempty assignee; appends a simulated in-memory assignment. |

The local adapter binds `127.0.0.1:8000`; Vite proxies `/api` to it. API Gateway is not configured.

### Data sources and quality

- Synthetic scenarios: deterministic normal/elevated/unavailable weather-like values; elevated risk is intentionally stale. Synthetic PM2.5 is not live.
- Open-Meteo Forecast API (`https://api.open-meteo.com/v1/forecast`): requested weather variables are `temperature_2m`, `relative_humidity_2m`, and `wind_speed_10m`. These are model-derived estimates, not direct sensor observations.
- Existing asset coordinates are the only coordinates used. All assets, maintenance records, and map placement are demonstration data.
- Earlier Codex execution checks failed with name-resolution error 11001. A later user-reported Windows application check returned Open-Meteo model estimates for all four demo assets on 2026-12-18. See the latest verification record below. Availability in other environments is not established.

### Risk model

`R = 0.35M + 0.25P + 0.15Va + 0.15D + 0.10C`

All components are validated within 0–100. `M` moisture/weather hazard, `P` pollution, `Va` vulnerability, `D` degradation, and `C` consequence. Fresh per-asset model humidity now supplies an unvalidated demo moisture proxy. Pollution and asset factors remain synthetic. Categories: Low 0–24.99; Medium 25–49.99; High 50–74.99; Critical 75–100. The formula is a demonstration prioritization heuristic, not a validated flashover probability.

## Twenty-requirement status matrix

Status reflects code present in the workspace, not discussion alone. “Reported” evidence is identified separately from checks rerun in this documentation task.

| # | Requirement | Status | Evidence / gap |
|---:|---|---|---|
| 1 | Explainable environmental-risk and inspection-prioritization purpose for a transmission maintenance coordinator | COMPLETE | README and dashboard language; weighted factors and ranked worklist in source. |
| 2 | Northern India demonstration region | COMPLETE | Dashboard region and Haryana/western Uttar Pradesh synthetic locations. |
| 3 | React, Vite, TypeScript frontend | COMPLETE | `frontend/package.json`, `src/App.tsx`, `vite.config.ts`. |
| 4 | Python AWS Lambda backend functions | PARTIAL | Lambda-compatible handler exists; no packaged/deployed Lambda function. |
| 5 | Amazon API Gateway API | PENDING | Local HTTP adapter only; no API Gateway definition or deployment. |
| 6 | Amazon DynamoDB persistence | PENDING | Local SQLite is implemented; no DynamoDB integration. |
| 7 | Amazon S3 frontend hosting | PENDING | Local Vite only; no bucket or hosting configuration. |
| 8 | Application runnable locally before AWS deployment | COMPLETE | README local commands; Python API and Vite proxy structure. |
| 9 | Environmental monitoring dashboard | COMPLETE | Metrics, environmental panel, quality/provenance display. |
| 10 | Transmission-asset map and details | PARTIAL | Illustrative CSS map and asset detail selection; coordinates are synthetic and map is not a geographic GIS layer. |
| 11 | Live weather via Open-Meteo where available | COMPLETE | User-reported Windows application check returned model estimates for four assets; availability varies by environment. |
| 12 | Live air-quality data where available | PENDING | No live air-quality provider/request. Synthetic PM2.5 is labelled as synthetic. |
| 13 | Deterministic normal, elevated-risk, unavailable fallback scenarios | COMPLETE | `ScenarioProvider` and tests. |
| 14 | Source provenance, timestamps, units, stale/missing quality | PARTIAL | Fields and UI display exist; Windows model response reported. Remaining edge/UI states need end-to-end verification. |
| 15 | Explainable asset-level formula and input validation | PARTIAL | Formula, factors, validation, and tests exist; live readings are not used to derive calibrated components and inputs are demo heuristics. |
| 16 | Low/Medium/High/Critical risk categories | COMPLETE | Threshold constants and boundary tests. |
| 17 | Ranked inspection worklist with contributing-factor explanations | COMPLETE | `dashboard()` sorts assets and returns factor contributions; UI renders them. |
| 18 | Alerts and alert history | PARTIAL | Threshold alerts are generated; SQLite history contains assignment events only. |
| 19 | Inspection assignment and maintenance history | PARTIAL | Local assignments persist in SQLite; maintenance history remains synthetic. |
| 20 | Responsive demo UI, automated local tests, cost-conscious secure AWS architecture | PARTIAL | Responsive CSS and backend tests exist. No frontend test coverage is evidenced, and AWS security/cost/deployment design is not implemented. |

## Verification record

### Latest reported checks (not rerun during this documentation task)

- Developer-reported: `python -m unittest discover -s backend\tests -v` — 14 tests passed.
- Developer-reported from `frontend`: `npm.cmd run build` — succeeded.
- Developer-reported manual check: inspection assignment UI worked.
- Developer-reported: synthetic/live local modes were checked; later user evidence contradicted the live-mode result. Treat actual running-server mode behavior as not verified until repeated against the current process.

The current suite has 14 test methods when counted from `test_app.py`; several use mocked providers. No tests were run during this status-documentation task.

### Commands

```powershell
python -m unittest discover -s backend\tests -v
Set-Location frontend
npm.cmd run build
```

## Limitations and operational boundaries

- Synthetic transmission assets, coordinates, weather scenarios, maintenance records, alert context, and some risk inputs are illustrative.
- Open-Meteo supplies model estimates, not sensor observations. Windows application success was reported; the separate Codex environment previously had DNS failures.
- PM2.5 is synthetic in fallback and absent from the live weather request.
- Local assignment and event state persists in SQLite. Alerts are generated on read, not durably recorded.
- No AWS resources have been deployed. Cloud hosting, durable hosted storage, monitoring and tested recovery remain outstanding.
- Risk scores do not establish flashover probability and must not be used for automatic grid control.

## Exact next task

Continue browser interaction verification and domain review of the unvalidated humidity proxy. Keep pollution explicitly synthetic until a supported source is approved. No cloud deployment is authorized.

## Progress log

- **2026-12-17:** Inspected project files and documented the implementation. Earlier test and live-mode reports above are historical.

### 2026-12-18 local verification

- Verification time approximately 12:38 UTC. The workspace has no Git repository. No listener was initially visible on port 8000. A temporary project server was launched for each smoke check using Python 3.11 and `backend/local_server.py`. The successful synthetic check used PID 15480 and the live check PID 12840. Both child processes were stopped after testing. No existing process was stopped.
- Separate command sessions could not reliably reach the server. Running the server and client in the same command session succeeded. An initial synthetic request timed out before the successful retry.
- Synthetic: HTTP 200, `synthetic`, deterministic demo provider, no quality flags, 27 °C, 58%, 11 km/h, synthetic PM2.5 46 µg/m³. Four illustrative assets returned. Generated at 12:38:54 UTC; scenario timestamp 11:38:54 UTC.
- Live: HTTP 200 at 12:38:18 UTC, `synthetic_fallback`, flags `provider_unavailable` and `fallback`. Open-Meteo was attempted for all four assets and returned URLError for each. No model timestamp or usable live values were returned. Values were the same synthetic normal scenario. The specific network cause was not established.
- Backend: `python -m unittest discover -s backend\tests -v` passed all 14 tests. Provider success and failure tests use mocks; these do not prove live provider access.
- Frontend: `npm.cmd run build` passed from `frontend` (TypeScript and Vite production build).
- No application code changed. The previous live/synthetic ambiguity was resolved for the temporary server. Real Open-Meteo success remains unverified. No AWS resources were accessed or changed.

### 2026-12-18 application diagnostic (12:44 UTC)

- User-reported Windows checks succeeded in PowerShell and standalone Python urllib (HTTP 200, valid current temperature and humidity). The exact standalone command and parameters were not supplied. This is separate from application verification.
- Started the documented project backend with `python backend\local_server.py` in a temporary child process (PID 14888), then stopped only that child after testing. Both local dashboard routes returned HTTP 200.
- Synthetic mode returned provider `Deterministic demo scenario`, provenance `synthetic`, no quality flags, and synthetic values 27 °C, 58%, 11 km/h and PM2.5 46 µg/m³.
- Live mode returned `synthetic_fallback`, provider `Deterministic demo scenario`, flags `provider_unavailable` and `fallback`. Attempted provider `Open-Meteo Forecast API` was unavailable with `missing` quality, null model time and no weather values. Each of FLS-NI-001 through FLS-NI-004 reported `URLError`.
- A temporary Python diagnostic called the actual provider's `_fetch` with a tracing opener. All four calls reported `URLError`, reason type `gaierror`, errno 11001. This indicates name resolution failed in this execution environment. Which hostname failed to resolve was not established.
- A standalone urllib request using the first asset's exact query parameters and a four-second timeout also returned `URLError`, `gaierror`, errno 11001. The application additionally sends Accept application/json and User-Agent FogLineSentinelDemo/0.1. No response reached parsing here. No application defect was established.
- The application requests temperature, humidity and wind in Celsius and km/h with Asia/Kolkata timezone, four seconds per asset. It validates timestamps, units and ranges, and records exception class names before falling back.
- `python -m unittest discover -s backend\tests -v` passed all 14 tests. Provider success/failure tests use mocks. Real application-level model estimates remain unverified.
- Next action is to run the documented backend on the user's Windows computer and request `http://127.0.0.1:8000/api/dashboard?mode=live&scenario=normal` in that same environment. Confirm `model_estimate`, model timestamp and values. If fallback persists, compare the exact successful standalone request and application parameters and capture the sanitized exception reason in that environment.
- No application code or AWS resources were changed.

### 2026-12-18 Windows application verification

The user supplied the following application-level results from Windows. These were not independently rerun in the Codex environment.

- `/api/dashboard?mode=live&scenario=normal` succeeded with `data_mode: live`, provider Open-Meteo Forecast API, status available, provenance `model_estimate`, and no quality flags. Retrieved at `2026-12-18T12:47:18.508718+00:00`. Model time `2026-12-18T18:15:00+05:30`. Summary temperature 13.8 °C, relative humidity 66.8%, wind 8.2 km/h. All four synthetic asset locations received model estimates. Pollution status was `not_requested`.
- `/api/dashboard?mode=synthetic&scenario=normal` returned `data_mode: synthetic`, provider Deterministic demo scenario, provenance `synthetic`, temperature 27 °C, humidity 58%, wind 11 km/h and synthetic PM2.5 46 µg/m³.
- The supplied risk components appeared identical across modes. Inspection of `backend/app.py` confirms `dashboard()` chooses moisture 38 and pollution 34 for the normal scenario in either mode, or 55 and 72 for elevated-risk. Asset factors come from the synthetic asset records. Weather values are returned separately and do not change any risk input.
- Fresh local checks passed 14/14 backend tests and the frontend production build. Provider tests use mocks. Earlier reported checks and the separate Codex DNS failures remain recorded below and above as historical evidence.
- No application code or AWS resources changed.

### Weather-to-risk and data-quality review — 2026-12-18

This was a source and test review. No application code, scoring formula, or AWS resources changed. The Windows results above remain user-reported evidence.

#### Confirmed data path

1. `OpenMeteoProvider._fetch()` requests temperature, relative humidity and wind for each synthetic asset coordinate. It parses the model timestamp, checks units and finite numeric ranges, and represents invalid or missing values as null. Incorrect units for a numeric field or an invalid timestamp reject that location's response.
2. `read()` retains per-location values and timestamps, computes a mean of available values for each dashboard field, and flags stale timestamps older than three hours or timestamps more than 15 minutes in the future. It counts a location as valid when any field is usable. A missing humidity value can therefore go unflagged at the overall quality level if all locations have some other usable field. A partial, stale or future-dated response can still have available status.
3. `dashboard()` uses the provider result when available and the selected deterministic scenario when unavailable. It marks the latter as synthetic fallback and retains attempted-source details. Synthetic unavailable scenarios have no weather values. Live pollution is not requested and its value is null.
4. The line `v = source["values"]` supplies the returned weather field only. Inside the asset loop, moisture is 38 and pollution is 34 for normal or unavailable scenarios, and 55 and 72 for elevated-risk. Vulnerability, degradation and consequence come from synthetic asset records. None of these inputs reads model weather or pollution values. This explains identical risk components between modes for the same scenario.
5. `score_risk()` validates the five components and calculates their weighted sum. `dashboard()` sorts by score descending and generates threshold alerts. The frontend renders that order and the returned factor contributions.

#### Missing-data findings

No weather null is currently converted to zero by the scoring path. Missing, stale and invalid weather also do not prevent scoring because fixed scenario inputs are always used. The unavailable scenario still produces scores, and its scoring provenance is not explicitly attached to each component. The current fallback quality flags are added only for available fallback sources. Pollution is a synthetic scenario input even in live mode and must not be presented as a measurement.

#### Proposed implementation for approval

- Add a small per-asset mapping step before `score_risk()`. Use only valid, fresh, correctly unit-labelled model humidity for a demonstration moisture proxy. A possible demo-only mapping is humidity percent to the same 0–100 input. This is an assumption requiring domain review and is not a validated flashover model. Keep temperature and wind as context until a supported mapping is approved.
- Reject missing, invalid, stale and future-dated humidity for that asset. Use the selected scenario's deterministic moisture value as an explicitly labelled synthetic fallback, retaining the reason and model timestamp where available. Preserve existing full-provider fallback behavior.
- Keep pollution explicitly scenario-based and synthetic. Return component provenance and quality alongside each score so mixed-source scores cannot be mistaken for fully live scores. Keep the formula, weights, category boundaries and asset factors unchanged.
- Test differing valid humidity per asset, boundary values including genuine zero, null, nonfinite and out-of-range values, wrong units, stale and future timestamps, partial responses, provider failure and deterministic fallback. Verify component provenance, scores and ranking, and ensure synthetic mode makes no provider calls.

The mapping is proposed only. No domain calibration or operational suitability has been established. Scores remain demonstration prioritization heuristics and must not drive automatic grid control.

### Demo humidity mapping implemented — 2026-12-18

The earlier review above describes the pre-implementation behavior. The approved demo mapping now uses each asset's Open-Meteo relative humidity percentage directly as its moisture component. For example, 66.8% maps to 66.8. This identity mapping is an unvalidated demonstration proxy and has no established engineering calibration.

- Accept a finite numeric percentage from 0 through 100 inclusive, with unit `%`, from the matching model-estimate location. Reject booleans and invalid or missing values.
- Require a timezone-aware model timestamp no later than the dashboard generation time and no more than three hours old. Any future timestamp is rejected for scoring, even within the provider's 15-minute future-quality tolerance.
- Use the scenario moisture value 38, or 55 for elevated-risk, when the location or humidity is missing or invalid, or the timestamp is invalid, future or stale. Record the reason per component. Full provider failure retains the existing synthetic fallback.
- Pollution remains scenario-based at 34 or 72 for elevated-risk. Asset factors remain synthetic. Each risk response includes component metadata identifying source, quality and mapping. The factor display shows provenance and fallback reasons.
- Formula, weights and category boundaries remain unchanged. Temperature and wind are context only. Mixed-source scores and synthetic fallback can change ranking and require careful interpretation.
- Fresh verification passed 21 backend tests and the frontend production build. Provider tests use mocks. No live provider request was verified for this implementation. AWS was untouched.

Domain review remains necessary before any operational use, including the humidity proxy, freshness policy, scenario pollution assumptions and score interpretation. The score must not drive automatic grid control.

### Data-quality visibility — 2026-12-18

- Dashboard source details distinguish model estimates, synthetic scenarios, synthetic fallback and unknown provenance. They show provider, model/scenario time, retrieval time, quality flags, attempted provider and fallback reason when supplied.
- Component details identify synthetic pollution and illustrative asset attributes, model humidity proxy provenance, and fallback reasons. Missing metadata and invalid timestamps receive explicit labels.
- The provider now reports field-level missing and invalid quality flags. Synthetic fallback flags are retained even when the selected scenario is unavailable. Responses from superseded dashboard requests are ignored when switching modes.
- Fresh checks passed 21 backend tests, 3 frontend presentation tests and the frontend production build. Tests use mocked provider responses and server-rendered component markup. Full browser interaction and real provider access were not checked in this milestone.
- The formula, weights, boundaries and humidity mapping remain unchanged. Domain review of the unvalidated proxy remains open. AWS was untouched.

### Browser and live-provider verification — 2026-12-18

- A fresh local HTTP check returned synthetic mode with HTTP 200 and synthetic provenance. Live mode returned HTTP 200 with `synthetic_fallback`, `provider_unavailable` and `fallback` at 13:08 UTC. All four provider requests reported `URLError`. No model timestamp or per-asset humidity was available. All moisture components used the normal synthetic value 38, with `provider_unavailable` reasons. Pollution and asset attributes remained synthetic.
- Successful live humidity-to-moisture mapping was verified with mocked responses in the backend suite. Real provider success was not verified in this run. The earlier user-reported Windows success remains historical.
- The in-app browser could not reach `http://127.0.0.1:5173/` and reported `ERR_CONNECTION_TIMED_OUT` after Vite started. Browser console, network activity and real-browser interactions remain unverified. The temporary Vite and backend processes were stopped.
- Added a quality-details disclosure and kept previous results visibly marked during refresh so mode controls remain available. Component tests using jsdom cover mode switching, opening and closing details, delayed responses, API errors, empty assets and fallback labels.
- `python -m unittest discover -s backend\tests -v` passed 21 tests. `npm.cmd run test` passed 7 tests and `npm.cmd run build` passed from frontend. The first frontend run had an ambiguous test selector; it was corrected before the passing rerun.
- Manual browser checklist on the user's computer
  1. Start the backend and Vite using the README commands. Open the Vite URL.
  2. Switch between live and synthetic modes. Check source labels, weather values, risk ordering and component reasons.
  3. Open and close Data quality details. Check timestamps, flags and fallback reasons. Try elevated-risk and unavailable scenarios.
  4. Switch modes rapidly and confirm the latest selection wins. Check the browser console and network panel for errors.
- No risk formula, mapping, category boundaries or AWS resources changed.

### Windows interpreter evidence and application review

- User-reported Python 3.11.9 at `C:\\Users\\jaswa\\AppData\\Local\\Programs\\Python\\Python311\\python.exe` successfully fetched Open-Meteo weather JSON using standalone urllib. The identity of the running dashboard process was not independently established.
- The application constructs a per-asset forecast query for temperature, relative humidity and wind, with Celsius, km/h and Asia/Kolkata parameters. It sends JSON Accept and a FogLine user agent, with a four-second timeout. The exact successful standalone URL was not supplied, so request equivalence is unverified.
- The provider currently records exception class names in `provider_errors` and returns labelled synthetic fallback when no usable locations remain. Earlier Codex diagnostics found `gaierror` 11001 beneath `URLError` in that environment. The Windows backend's underlying exception remains unknown.
- No network-security diagnostics or system settings were inspected. No application fix or new diagnostic logging was applied because the Windows failure cause has not been established. No fresh real-provider success was verified in this review.
- Fresh checks passed 21 backend tests, 7 frontend tests and the frontend production build. Provider tests use mocks. No AWS resources were changed.
- A fresh temporary backend launched with the reported Python 3.11 executable (PID 15776) returned HTTP 200 for both dashboard modes. Live mode returned `synthetic_fallback`, flags `provider_unavailable` and `fallback`, and four `URLError` entries with zero model locations. The temporary process was stopped. The original running process was not inspected.

### Latest application review

- Windows DNS, TCP and standalone Python success were supplied by the user. The exact standalone request parameters and the original running backend identity remain unverified.
- The local adapter binds to 127.0.0.1:8000 using `python backend\\local_server.py`. Vite forwards `/api` to that address. The provider constructs separate coordinate queries including temperature, humidity, wind, units and timezone, with JSON Accept and a FogLine user agent. Its timeout is four seconds per request.
- The previous temporary handler diagnostic recorded `URLError` wrapping `gaierror` with errno 11001 on all four requests. That occurred on a temporary local port in the execution environment. The documented port was unreachable from that command session. This evidence does not establish the cause on the user's Windows desktop.
- No new live request or system configuration inspection was performed in this review. No application fix or diagnostic logging remains.
- Fresh checks passed 21 backend tests, 7 frontend tests and the production build. Provider tests use mocks.

### Latest reported live-provider verification

The user reports that the latest local dashboard request returned `data_mode: live`, provider `Open-Meteo Forecast API`, status `available` and provenance `model_estimate`. This is application-level live-provider evidence for that run. Earlier fallback and name-resolution failures remain historical, and their root cause has not been established for the Windows backend.

Previously verified automated checks passed 21/21 backend tests and 7/7 frontend tests. The reported `npm.cmd run build` succeeded, including TypeScript compilation. Provider tests use mocks and do not independently establish live availability. No tests or requests were rerun for this documentation update.

Weather values are model estimates, not direct sensor observations. Assets and pollution inputs remain synthetic, and the humidity proxy remains unvalidated. Assignments and history are in memory and reset on restart. Durable persistence, security review, monitoring and deployment work remain outstanding. The formula, weights, boundaries and architecture are unchanged.

### SQLite persistence implemented

- The local backend now stores current assignments, immutable events and processed requests in SQLite through the `AssignmentRepository` contract. Schema version 1 is initialized on first use using SQLite's `user_version`.
- The default database is `backend/data/fogline.sqlite3` relative to the project. Set `FOGLINE_DB_PATH` to use another stable local path. The default directory and SQLite files are ignored by Git.
- Assignment, event and request result are committed together. Current assignments carry a version. Dashboard `assigned_to` reflects the current record.
- `POST /api/assignments` accepts optional `request_id` and `expected_version`. New writes return 201, identical retries return the original record with 200, and conflicting request IDs or versions return 409. Invalid input returns 400 and storage failures return 503.
- Clients omitting a request ID receive a server-generated ID. Repeating such a request can create another event. The frontend retains its request ID for an unconfirmed retry and refreshes after conflicts.
- Existing process-memory records are not automatically imported. Back up the local database before moving it and preserve any needed in-memory history before switching versions.
- Verification passed 26 backend tests, 9 frontend tests and the production build. Provider behavior was tested with mocks. No live-provider or AWS verification was performed.
- The risk formula, humidity mapping, fallback behavior and synthetic labels remain unchanged. Hosted persistence and deployment remain outstanding.

### Reported SQLite acceptance results

- The user reports schema version 1 and integrity `ok` for `backend/data/fogline.sqlite3`. Tables are `assignments`, `assignment_events` and `processed_requests`.
- Local backend restart persistence is verified by the reported manual acceptance test. The backend was stopped and restarted. `GET /api/dashboard?mode=synthetic&scenario=normal` returned the existing assignment for `FLS-NI-001` — Yamuna Crossing 132 kV, assignee `Persistence Acceptance Demo`, version `1`. The original assignment event `91a2aa1d-870a-41ca-8896-abe3be8ead3b` was present with request ID `eda9eb1f-9079-40cb-9720-45e3daf3a724`.
- The SQLite backup API produced a backup and a separate restore-check copy. Both reported integrity `ok` and matching counts of one assignment, one event and one processed request.
- These are user-supplied results. Integrity and counts do not prove complete logical equivalence. No live database replacement, off-device backup, disaster recovery or corruption recovery was tested. The demonstration assignment remains stored.
- Backup and restore-check artifacts are excluded by the default data directory and filename patterns in `.gitignore`. The repeatable procedure is documented in [BACKUP_RESTORE.md](BACKUP_RESTORE.md).

### Automated SQLite recovery check

- Added a disposable database test using the actual repository and SQLite backup API. It compares complete assignment, event and processed-request rows across the source, backup and restored copies, checks integrity and schema, and verifies deduplication after restoration. Connections are restricted to temporary paths.
- The new test passed (1/1), and the complete backend suite passed (27/27). No frontend code changed, so frontend tests and build were not rerun for this backend-only test. Provider tests use mocks.
- The automated check does not establish a real backend restart, live weather availability, live database replacement or deployed recovery. The separate manual acceptance test confirms local restart persistence. Disk-failure, corrupted-database, off-device and hosted recovery remain unverified.

### Backup retention and recovery policy

- [BACKUP_RESTORE.md](BACKUP_RESTORE.md) now proposes seven daily and four weekly verified snapshots, protected copies, separate-file recovery, and handling for failed or interrupted copies and insufficient space. No rotation or scheduler has been implemented.
- The proposed 24-hour RPO and 4-hour RTO are targets pending a timed operational exercise. Off-device storage is a future option and has not been connected or tested.
- The disposable recovery test passed (1/1). No live database or existing backups were modified. Manual restart acceptance remains verified; disaster recovery remains unverified.

### Controlled recovery exercise

- Added a repeatable disposable exercise with snapshot age and elapsed-time reporting. It validates complete rows, integrity, schema, assignment history, event immutability and request deduplication.
- The targeted recovery suite passed 2/2 and the full backend suite passed 28/28. The standalone exercise passed with snapshot age 0.047 seconds at validation and elapsed time 0.094 seconds. These measurements cover only the disposable exercise.
- The 24-hour RPO and 4-hour RTO remain targets. No live cutover, device-loss, corrupted-database or hosted recovery was verified.

### Hosted persistence specification

- The future DynamoDB adapter contract, keys, transactions, ordering, retry behavior, offline tests and migration gates are specified in [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md#hosted-persistence-specification).
- SQLite remains the local default. Hosted selection must be explicit and must never fall back to SQLite. Initial request results have no automatic expiry. The initial hosted demo may start fresh without importing local records.
- No adapter was implemented or hosted behavior verified. Security, cost, backup, recovery and deployment approvals remain outstanding. No tests were run for this specification update.

### Offline DynamoDB adapter

- Added `DynamoDBRepository` and explicit storage selection. SQLite remains the default. Hosted failures return storage unavailable without opening SQLite.
- The adapter constructs conditional three-item transactions, retains request results without expiry, resolves uncertain outcomes using the original request ID, and queries paginated history in deterministic timestamp order.
- The offline repository contract suite passed 14/14 and the complete backend suite passed 42/42. Tests used temporary SQLite files and an in-memory DynamoDB client double. No AWS service or live weather provider was contacted.
- Hosted transaction semantics, service limits under load, deployment and hosted recovery remain unverified. No SQLite records were migrated.

### DynamoDB reliability fixes

- Cancellation handling now distinguishes supported conditional, transient and permanent reason codes. Missing or incomplete reasons stop retries after a request-result lookup.
- Processed-request records are validated before replay. Malformed records return storage unavailable through the existing 503 response.
- Assignment retries check the injected monotonic clock before reads and writes. SDK connection and read timeouts are shorter than the configured retry budget. An in-flight synchronous call cannot be interrupted by the deadline check.
- The targeted offline suite passed 19/19 and the complete backend suite passed 47/47. Tests used an in-memory client double and temporary SQLite databases. Neither boto3 nor botocore was installed in this environment, so the SDK exception model and hosted behavior remain unverified.

### DynamoDB query-result validation

- Assignment and event query results now validate required fields, types, timestamps and record keys before returning data. Assignment updates also validate the existing record before checking its version.
- Malformed records and query pages raise `StorageUnavailable`, which the API maps to 503. Valid results retain the existing ordering and response fields.
- The targeted offline suite passed 22/22 and the complete backend suite passed 50/50. Frontend tests passed 9/9 and the production build passed in offline npm mode. DynamoDB tests used the client double; real service behavior remains unverified.
