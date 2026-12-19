# FogLine Sentinel

FogLine Sentinel is a local-first demonstration dashboard for transmission inspection prioritization in Northern India. It combines weather-model estimates with illustrative asset factors and presents an explainable ranked worklist.

## Architecture

React + Vite + TypeScript calls a Python Lambda-compatible API. The local HTTP adapter runs on port 8000 and Vite proxies `/api` to it. SQLite is the local default. An offline-tested DynamoDB adapter is available through explicit configuration for a future hosted demonstration. The proposed hosted architecture uses CloudFront and S3 for the frontend and API Gateway, Lambda and DynamoDB for the API and persistence. No hosted deployment has been verified.

## Run locally

From the project root in PowerShell

```powershell
python -B -m unittest discover -s backend\tests -v
python backend\local_server.py
```

In another window

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open the URL printed by Vite. No AWS credentials are required for local use.

## Verification

```powershell
python -B -m unittest discover -s backend\tests -v
Set-Location frontend
npm.cmd test
npm.cmd run build
```

## Data and risk

Open-Meteo supplies temperature, humidity and wind model estimates, not direct sensor observations. The humidity-to-moisture mapping is an unvalidated demo proxy. Assets, coordinates, maintenance history and pollution factors are synthetic. Live pollution is not requested. Unavailable weather triggers an explicitly labelled deterministic synthetic fallback. Synthetic scenarios include normal, elevated-risk and unavailable.

`R = 0.35M + 0.25P + 0.15Va + 0.15D + 0.10C`

M is moisture, P pollution, Va vulnerability, D degradation and C consequence. Categories are Low below 25, Medium below 50, High below 75 and Critical through 100. Scores are demonstration heuristics, not validated failure probabilities. They must never automatically control electrical infrastructure.

## API routes

- `GET /api/dashboard?mode=synthetic&scenario=normal` or `mode=live`
- `GET /api/assets/{id}`
- `GET /api/events`
- `POST /api/assignments` with `asset_id`, `assignee`, optional `request_id` and `expected_version`

A new assignment returns 201, an identical replay 200, invalid input 400, a conflict 409 and unavailable storage 503. Local assignment history persists in SQLite. Client request IDs support safe replay.

## Build and deployment preparation

See [deployment preparation](docs/DEPLOYMENT.md) for packaging, configuration and release steps. Set `VITE_API_BASE_URL` to the public API base including `/api` when building for a hosted environment. Leave it unset for the local proxy. Infrastructure provisioning is pending.

## Three-minute demo

1. Introduce the coordinator and illustrative region.
2. Show the ranked worklist, factor explanations and data-quality details.
3. Switch to live mode and inspect model provenance or explicit fallback.
4. Assign a demo inspection and show the event history.
5. Show verified hosted services only after deployment has been approved and tested.

See [submission draft and video script](docs/WINTER_HACKS_SUBMISSION.md), [project status](docs/PROJECT_STATUS.md), and [implementation plan](docs/IMPLEMENTATION_PLAN.md).
