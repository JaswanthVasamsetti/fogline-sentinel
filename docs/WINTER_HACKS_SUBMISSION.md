# Winter Hacks submission draft

## FogLine Sentinel

FogLine Sentinel helps a transmission maintenance coordinator prioritize inspections across an illustrative Northern India network. It combines Open-Meteo weather-model estimates with synthetic asset and pollution factors, explains each component, and presents a ranked worklist with simulated assignments.

The React, Vite and TypeScript dashboard calls a Python Lambda-compatible API. Local development uses SQLite; an offline-tested DynamoDB adapter is available for a future hosted demonstration. If weather retrieval fails, the application explicitly labels its deterministic synthetic fallback.

The Lambda ZIP was built locally and passed archive integrity and required-file checks. The HTTP API adapter passed 3/3 local tests. Python 3.12 runtime compatibility and hosted API, DynamoDB and frontend behavior remain unverified. No AWS resources have been deployed.

The score is a demonstration heuristic. It has not been validated as a failure probability and must not control electrical infrastructure. Assets, maintenance records and pollution factors are synthetic.

**AI coding tool** — OpenAI Codex assisted with implementation and testing.

**Hosted URL** — Add only after an approved deployment and successful verification.

## Three-minute video script

| Time | Show and say |
|---|---|
| 0:00–0:25 | Introduce the maintenance coordinator and the inspection-prioritization problem. State that the assets and maintenance data are illustrative. |
| 0:25–1:00 | Show the dashboard, ranked assets and component explanations. Explain that the weighted score is an unvalidated demonstration heuristic. |
| 1:00–1:30 | Switch weather modes. Show model timestamps, provenance and fallback labels. Explain that Open-Meteo provides model estimates and pollution is synthetic. |
| 1:30–1:55 | Assign a demonstration inspection and show the resulting history. |
| 1:55–2:35 | After actual deployment, show the hosted dashboard and the corresponding API Gateway, Lambda and DynamoDB usage in AWS. Show only verified results. If hosting is not verified, record this segment only after it is available. |
| 2:35–3:00 | Identify OpenAI Codex as the AI coding tool. Summarize the local tests and remaining domain-validation work. |
