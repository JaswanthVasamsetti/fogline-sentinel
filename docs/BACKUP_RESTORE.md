# Local SQLite backup and restore check

Run these commands from the project root in PowerShell. They create new copies and never replace the live database. Use the same `FOGLINE_DB_PATH` setting as the backend if configured. The default is `backend/data/fogline.sqlite3`.

## Create a backup

Use Python's SQLite backup API for a consistent snapshot, including when the application is running. The destination must not already exist.

```powershell
$db = if ($env:FOGLINE_DB_PATH) {
    [System.IO.Path]::GetFullPath($env:FOGLINE_DB_PATH)
} else {
    Join-Path (Get-Location).Path 'backend\data\fogline.sqlite3'
}
$backup = "$db.$([guid]::NewGuid()).backup"
$copy = @'
import sqlite3, sys
from contextlib import closing
from pathlib import Path

source = Path(sys.argv[1]).resolve()
destination = Path(sys.argv[2]).resolve()
if not source.is_file():
    raise SystemExit("Source database does not exist")
with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
    with destination.open("xb"):
        pass
    with closing(sqlite3.connect(destination)) as dst:
        src.backup(dst)
        integrity = dst.execute("PRAGMA integrity_check").fetchone()[0]
        version = dst.execute("PRAGMA user_version").fetchone()[0]
        print("Integrity:", integrity, "Schema:", version)
        if integrity != "ok" or version != 1:
            raise SystemExit("Unexpected database state")
        for table in ("assignments", "assignment_events", "processed_requests"):
            print(table, dst.execute("SELECT COUNT(*) FROM " + table).fetchone()[0])
'@
$copy | python -B - $db $backup
if ($LASTEXITCODE -ne 0) { throw 'Backup verification failed. Do not use this copy.' }
```

## Verify a separate restore copy

```powershell
$restoreCheck = "$db.$([guid]::NewGuid()).restore-check"
$copy | python -B - $backup $restoreCheck
if ($LASTEXITCODE -ne 0) { throw 'Restore check failed. Do not replace the live database.' }
```

Compare the schema version and all three counts between the backup and restore-check copy. Integrity should be `ok` and the schema version should be 1. Counts and integrity checks do not establish full logical equivalence. For stronger verification, compare the stored rows and relationships in the two copies.

Keep verified backups in an approved separate location and define a retention schedule. If copying fails, the newly created destination may be incomplete. Do not use it as a backup.

## Automated disposable recovery check

From the project root, run `python -m unittest discover -s backend\tests -p test_sqlite_recovery.py -v`.
The test creates a repository in a temporary directory, writes an assignment and reassignment, and uses SQLite's backup API twice to create a backup and a separate restored copy. It checks integrity, schema version, tables and complete stored rows, then reads the restored history and replays a request to verify deduplication. Database connections are restricted to the three temporary paths and closed before cleanup, including on assertion failure.

This checks a local disposable database. It does not verify a backend process restart, live-provider availability, replacement of the live database, or off-device recovery.

## Controlled recovery exercise

From the project root, run `python -B backend\recovery_exercise.py`. The exercise accepts no database paths and creates its own temporary directory. It writes representative assignments, creates a snapshot and restores it to a distinct file using SQLite's backup API. It checks integrity, schema version, complete rows, current assignment, event immutability and request replay. Connections close before the temporary directory is cleaned up, including on failure. Existing databases and backups are never selected.

The command prints elapsed seconds and the age since snapshot creation began, measured at validation. This age is a local exercise measurement, not the age of a production backup. Elapsed time includes temporary setup and cleanup, and excludes detection, operator response, live cutover and service validation. These measurements do not establish the proposed 24-hour RPO or 4-hour RTO. A failure exits with an error; investigate the failed check before repeating.

Run the targeted checks with `python -B -m unittest discover -s backend\tests -p test_sqlite_recovery.py -v`.

## Manual local restart acceptance

The reported manual acceptance test confirmed that the backend was stopped and restarted. After restart, `GET /api/dashboard?mode=synthetic&scenario=normal` returned the existing assignment for `FLS-NI-001` — Yamuna Crossing 132 kV, assignee `Persistence Acceptance Demo`, version `1`. The original assignment event `91a2aa1d-870a-41ca-8896-abe3be8ead3b` was present with request ID `eda9eb1f-9079-40cb-9720-45e3daf3a724`.

This verifies local process restart persistence. Disk-failure, corrupted-database, off-device and hosted recovery remain unverified.

## Recovery planning

The commands above do not restore the live database. For an actual recovery, stop the identified FogLine backend, preserve the current database and any associated SQLite journal files, and verify a backup in a separate location first. Plan the replacement and rollback before changing the configured database. Confirm expected assignments and event IDs after restarting the backend. A destructive restore, off-device recovery and corrupted-database recovery have not been tested.

## Proposed local retention policy

These are proposed operating rules for the local demonstration. No scheduler or automatic deletion is configured.

- Create a daily snapshot at a consistent time using the SQLite backup API above. Keep the latest seven successful daily snapshots and one verified weekly snapshot for each of the latest four weeks. A weekly snapshot may be promoted from a daily snapshot, provided it has an independent retained copy before the daily expires.
- Record the UTC snapshot time, filename, schema version, integrity result and verification outcome in an operator log. Treat only fully completed, validated snapshots as eligible for retention. Keep partial or failed copies clearly marked and exclude them from recovery selection.
- Review expiration candidates manually. Protect the active database, its journal files, all in-progress copies, the newest verified backup and at least one other independently retained verified backup. Never remove the only valid backup. If there are too few valid copies, a copy fails validation, or the path is ambiguous, suspend rotation and investigate.
- Before any separately authorized future cleanup, resolve paths and check file identity against the active database and protected copies, including aliases. Do not delete anything as part of this procedure. Retention counts are minimum targets when enough verified copies exist, not a reason to discard the last good copy.
- The proposed recovery point objective (RPO) is 24 hours and recovery time objective (RTO) is 4 hours. These are targets pending operational testing. Track the age of the last verified snapshot and escalate a missed daily backup; weekly copies alone do not meet the RPO.

## Backup completion and equivalence

Check free space before starting. Allow room for the snapshot, a separate restore-check copy and filesystem headroom. If space is insufficient, stop and arrange another approved destination. Do not remove existing backups to make space.

Use a unique destination created with exclusive access as shown above. Open the source read-only and use SQLite's backup API even while the backend is running. Do not copy the active database file directly. Record success only after the backup closes and its integrity and schema checks pass. A failed or interrupted copy is not a valid backup. Leave existing verified copies untouched and use a new destination for a retry.

Restore the selected backup to a new file using the backup API. On the backup and restored copy, require `PRAGMA integrity_check` to return only `ok`, `PRAGMA user_version` to return 1, and the three expected tables to exist. Compare all rows in `assignments` ordered by `asset_id`, `assignment_events` ordered by `event_id`, and `processed_requests` ordered by `request_id`. Include timestamps, versions, event IDs, payloads and stored results. Compare the two copies to each other, since the active database may change during a backup. The disposable recovery test above exercises full row comparison.

If a backup is corrupt or equivalence fails, mark it unusable, preserve it for investigation, and try an older verified copy into another new file. If restore fails or is interrupted, do not use the partial file or change the live database. Check available space and retry with a fresh destination. Escalate if no verified copy remains.

## Recovery exercise and acceptance

1. Select a verified backup and record its age and the exercise start time. Keep the live database and all existing backups untouched.
2. Restore into a new, separate file. Run the integrity, schema, table and full-row comparisons above. Confirm current assignments and their event and request records agree.
3. For an isolated application check, use a separate backend instance only after confirming its configured database path points to a disposable copy of the restored file. Use a separate local port if needed. Check the dashboard assignment and original event and replay a recorded request with the same content to confirm deduplication. Never point the exercise at the live database.
4. Record elapsed time, snapshot age, results and any failures. Accept the exercise only if all checks pass and the 24-hour RPO and 4-hour RTO targets are met. Otherwise record the gap and repeat after resolving it.
5. Any real cutover needs separate approval and a rollback plan. Preserve the original database and associated journal files after stopping the identified backend. Prefer a verified separate database path for the proposed cutover, and retain the original for rollback. No cutover is part of this exercise.

## Future off-device copies

Select an approved independent storage location later. Transfer completed, verified snapshots, verify the transferred copy again, and record its age and location. Keep independent retention and test restoration without relying on the original device. Until this is implemented and exercised, device loss remains an open risk. No cloud provider is selected or connected.
