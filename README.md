# ECO:ON V0.7 — code-only / private repository staging
Facility energy analytics, operational review, targets and reporting. This archive intentionally excludes all institution datasets, analysis outputs, databases, backup archives, credentials, and internal reports. Do not publish the private preview or complete private source package.

## Local trial
Python 3.10+; install requirements.txt. Put authorized data.json, analytics_v05.json and weather_reanalysis.json in a separately access-controlled directory outside this repository and set ECOON_DATA_DIR to its absolute path. Do not use real credentials in tests.
Run python auth_local.py --db PATH_TO_PRIVATE_DB create staff01 editor "Input staff" and separately create a reviewer; passwords are prompted privately. Run python server.py --db PATH_TO_PRIVATE_DB. The app listens on loopback only (127.0.0.1:8765), NOT an external deployment. Start with an isolated database; do not point at an existing production database.

## Checks
python test_code_only.py uses synthetic test data in a temporary directory. The GitHub workflow does not deploy anything, and requires no production secrets. The deployed PostgreSQL schema/RPC are review-only drafts; no remote database has been modified. Follow deploy/DEPLOYMENT.md before any remote action.

## V0.8 code-only cloud staging
cloud_lab/npm ci and npm test run the isolated SQL permission and locked-schema tests on PGlite. The actual-data migration verification is deliberately excluded from this code-only package. A locked staging migration may already have been applied in the target deployment: inspect the migration history and never blindly rerun. No live project details, API keys, deployment receipts or data files are included. The cloud integration is not ready for production; no API opening, Auth memberships or real data import is performed by CI. Refer to deploy/DEPLOYMENT.md.

## V0.10 (locked)
- `deploy/07_v10_LOCKED.sql`: adds review and membership audit tables; schema and functions remain inaccessible to anon/authenticated.
- `cloud_lab/test_v10.mjs`: synthetic two-facility role/approval test; no real accounts or center values.
- `web/cloud.html`: standalone synthetic workflow prototype; no network or credentials.
- Existing account reuse requires separately identified account and membership enrollment, selected API exposure, real JWT verification and regression tests. Never expose all RPCs by blanket grant in production.

## V0.11
Read-only online pilot: authenticated membership probe and approved report only.
The production schema UI must retain existing schemas and add ecoon_api only;
never expose ecoon. SQL allowlist in 08, emergency revoke in 09.
online.html is disabled by default; a separately configured test file uses only
a publishable key, not a service role key or actual data.
Run npm test in cloud_lab for SQL/API-role and mocked browser flow.

## V0.12
Report-first dashboard in web/dashboard_v12.html, with annual selection, partial coverage,
same-period comparable variance, monthly stacked chart, utility mix and print styles.
The default code-only HTML is intentionally disabled and includes no real data or key.
Private offline preview is built separately and never committed. Authenticated online
mode uses only the two V0.11 read APIs; forecast, weather, solar and equipment details
stay unavailable online until separately authorized.
