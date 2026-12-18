# FogLine Sentinel

Local-first environmental risk monitoring and inspection prioritization demo for synthetic Northern India transmission assets.

## Implementation plan

1. Provide a Python Lambda-compatible API with a local HTTP adapter and shared provider schema.
2. Add deterministic synthetic assets, normal/elevated/unavailable scenarios, explainable weighted scoring, and explicit quality/provenance.
3. Render a responsive React dashboard with ranked assets, map-style plot, details, alerts, history, and assignment controls.
4. Test score boundaries, source provenance, fallback and stale handling, and API responses locally.
5. Consider API Gateway, Lambda, DynamoDB, and S3 deployment only after local acceptance and explicit approval.

## Risk model

`R = 0.35M + 0.25P + 0.15Va + 0.15D + 0.10C`

Each component is normalized to 0–100 and the weighted result remains in that range. Categories are Low (0–24.99), Medium (25–49.99), High (50–74.99), and Critical (75–100). Factors are transparent demonstration heuristics, not calibrated engineering measurements. This score is not a validated flashover probability and must not drive automatic grid control.

## Local setup (Windows PowerShell)

Requirements: Python 3.11+, Node.js 20+, and npm. No AWS credentials or AWS resources are needed.

```powershell
cd C:\Users\jaswa\Documents\Codex\2026-12-17\fogline-sentinel
python -m unittest discover -s backend\tests -v
python backend\local_server.py
```

In another PowerShell window:

```powershell
cd C:\Users\jaswa\Documents\Codex\2026-12-17\fogline-sentinel\frontend
npm.cmd install
npm.cmd run dev
```

Open the Vite URL printed by npm. Select `normal`, `elevated-risk`, or `unavailable` to inspect deterministic scenarios. The local server exposes `GET /api/dashboard`, `GET /api/assets/{id}`, `GET /api/events`, and `POST /api/assignments` on port 8000; Vite proxies `/api` there.

Open-Meteo Forecast API (`https://api.open-meteo.com/v1/forecast`) supplies backend-requested model estimates for the four existing illustrative asset coordinates. It requests current 2 m temperature, relative humidity, and 10 m wind speed in Celsius and km/h using `Asia/Kolkata`. The provider uses a 4-second timeout. Model timestamps and retrieval timestamps are returned separately. These are model-derived estimates, not direct sensor observations. The API does not request live air quality; PM2.5 displayed in deterministic demo scenarios is synthetic only and is not used as a live measurement.

## Data modes and configuration

- Default local mode is deterministic synthetic data; it makes no external calls.
- In the dashboard choose **Open-Meteo live** to request current model data. If the provider fails or returns no usable readings, the API returns the selected deterministic scenario with `provenance: synthetic_fallback`, a fallback quality flag, and the attempted-provider details.
- Use `?mode=live` or `?mode=synthetic` on `/api/dashboard`, or set `FOGLINE_DATA_MODE=live|synthetic` for the local server default. Query parameters override the environment setting.
- In synthetic mode, select normal, elevated-risk, or unavailable scenarios. Elevated-risk is intentionally flagged stale; unavailable returns missing data. All scenario values are deterministic for a given request timestamp and marked synthetic.
- No API key is needed. Requests run in the Python backend only. Provider errors, malformed responses, missing fields, invalid ranges, and stale model timestamps are surfaced through safe quality flags; unusable responses trigger fallback.

Weather and the illustrative risk factors are not calibrated operational measurements. Weather alone does not establish flashover probability, and this demonstration prioritization score must not control grid operations. Open-Meteo availability, model coverage, latency, and terms should be reviewed before operational use.

Assignments and events in this slice are in-memory and reset on restart. All assets and maintenance records are synthetic. AWS deployment and billable resources are out of scope.
