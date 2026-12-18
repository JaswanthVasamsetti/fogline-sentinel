# FogLine Sentinel project instructions

## Before changing code

- Inspect the current project files and relevant tests before editing. Preserve working features and the agreed stack: React, Vite, TypeScript, Python Lambda-compatible functions, API Gateway, DynamoDB, and S3 hosting. Do not substitute frameworks or storage without explaining why and getting approval.
- Explain the intended change and its scope before making significant changes. Prefer small, reviewable steps.
- Run the relevant tests/build after each meaningful code change. Never say a check passed unless it was actually run and passed; distinguish mocked verification from real provider or deployed-system verification.
- Update `docs/PROJECT_STATUS.md` after each significant milestone and keep `docs/IMPLEMENTATION_PLAN.md` aligned with the actual project.

## Data and safety

- Never invent live data, asset coordinates, survey results, maintenance records, or operational outcomes. Existing sample assets and maintenance history are synthetic; label them that way.
- Keep Open-Meteo weather explicitly identified as model-estimated data, not direct sensor observations. Preserve its source/model timestamp, retrieval timestamp, and quality flags.
- Keep deterministic scenario fallback visibly labelled synthetic. Never label fallback values or synthetic PM2.5 as live. Handle absent, stale, invalid, and unavailable data explicitly.
- The risk score is a demonstration prioritization heuristic, not a validated flashover probability and not a basis for automatic grid control. Preserve its formula, category boundaries, and tests unless an approved change is documented.

## AWS boundaries

- Do not create, deploy, modify, or delete AWS resources without the user's explicit approval after explaining likely costs and security implications. Do not incur charges as part of local development.
- Do not access credentials, print secrets, modify AWS configuration, or execute/change unrelated AWS startup hooks.
- Keep local development and automated tests usable without AWS credentials or AWS resources.
- Before any approved deployment, review least privilege, public access, encryption, secrets handling, logging/monitoring, costs, backups, recovery, and rollback.

## Communication and completion

- State what changed, why, how it was checked, and what remains unverified.
- Treat provider mocks as code-path verification only; they do not establish internet access, live provider availability, or live data correctness.
- Do not discard or rewrite unrelated user changes. If Git becomes available, inspect status before edits and preserve existing work.
