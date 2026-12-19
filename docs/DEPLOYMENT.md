# Deployment preparation

The proposed demonstration region is `ap-southeast-2`. No hosted resources or URL have been verified. Infrastructure provisioning and configuration require a separate review and approval. No infrastructure template is included in this milestone.

## Local artifacts

1. The local package was built using Python 3.11.9. Python 3.12 is the proposed Lambda runtime; direct runtime compatibility remains unverified. Use Node.js with the frontend lockfile.
2. Run `python -B scripts/package_lambda.py` from the project root. It installs the pinned dependencies into a temporary staging directory and writes `build/fogline-lambda.zip`. This requires access to a Python package index. The handler is `lambda_entry.handler`.
3. Set `VITE_API_BASE_URL` to the deployed API base including `/api` before running `npm.cmd run build` in `frontend`. For local development leave it unset. The value is embedded in the browser bundle and must be a public URL.
4. Keep the previous ZIP and frontend build as separate release artifacts. Record the source revision and build results.

## Package verification

`build/fogline-lambda.zip` was created successfully and passed ZIP integrity validation. It contains 2,667 files, 14,268,418 bytes compressed and 20,262,772 bytes uncompressed. The required `lambda_entry.py`, `app.py`, `persistence.py`, and `dynamodb_repository.py` are present. No `.so`, `.pyd`, or `.dll` files were found. The configured handler is `lambda_entry.handler`.

The HTTP API adapter passed 3/3 local tests. Archive checks do not establish Python 3.12 runtime compatibility or hosted behavior. The earlier package-index DNS failure is superseded by the successful archive creation.

## Proposed release sequence

1. Obtain approval and complete the outstanding infrastructure review. Confirm the region and budget before provisioning anything.
2. Prepare the DynamoDB table with string partition key `PK` and sort key `SK`. Use a fresh demonstration dataset. Configure the Lambda runtime as Python 3.12 and set `FOGLINE_STORAGE=dynamodb` and `FOGLINE_DYNAMODB_TABLE` to the table name.
3. Connect an HTTP API to the Lambda handler using payload format 2.0. The adapter accepts `/api/*` paths. Check API responses before publishing the frontend.
4. Build the frontend with the actual API base and publish the build through the approved S3 and CloudFront setup. Record the real URL only after verification.
5. Verify synthetic mode, live-provider provenance or explicit fallback, assignment replay and persistence in the hosted environment. Capture actual results and demonstrate the hosted services in the video.

## Costs and recovery

Estimate request volumes, Lambda duration, DynamoDB reads/writes and storage, API requests, S3 storage, CloudFront transfer and logs before release. No cost estimate is reliable without traffic and retention assumptions.

If a release fails, restore the prior frontend and Lambda artifacts and check API compatibility. Preserve hosted records and reconcile writes before any storage cutover. Retain backups and exercise restoration separately. Retire demonstration resources only after approval and after confirming retention needs.

The hosted demonstration has not been tested. Authentication and API access controls remain unresolved. A separately approved infrastructure configuration and operational review are prerequisites to deployment.
