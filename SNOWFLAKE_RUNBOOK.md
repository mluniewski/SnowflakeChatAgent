# Snowflake Deployment Runbook

This runbook recreates the application in a Snowflake account that has access to the SafeGraph US
Open Census Marketplace listing. Administrative roles are used only for bootstrap and reviewer-user
creation; the deployed application runs with `CENSUS_CHAT_APP_OWNER_ROLE`.

## Prerequisites

- A Snowflake account in a region where Cortex Analyst is available.
- The Marketplace database imported into the account.
- Cortex Analyst enabled for the account.
- Python 3.11+ for local bundle and Semantic View generation.
- Optional: Snowflake CLI for repeatable Streamlit deployment.

The checked-in SQL expects the imported database name:

```text
US_OPEN_CENSUS_DATA_NEIGHBORHOOD_INSIGHTS_FREE_DATASET
```

If the imported name differs, update the fully qualified source references only after running the
discovery script.

## 1. Verify account and source objects

Run `sql/010_discover_source.sql` with a role that can inspect the imported Marketplace database.
Confirm the expected 2020 CBG and metadata objects, field spelling, identifier types, and release
period before creating the serving layer.

Useful account checks:

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_REGION(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
SHOW DATABASES LIKE '%CENSUS%';
SHOW PARAMETERS LIKE 'ENABLE_CORTEX_ANALYST' IN ACCOUNT;
```

This deployment uses the SafeGraph 2020 release corresponding to the 2016–2020 ACS 5-year estimate.
Do not silently substitute a different release without updating the serving SQL, Semantic View,
tests, and user-facing labels.

## 2. Create roles, warehouse, and schemas

Review `sql/001_setup.sql`, especially the Marketplace database name and resource-monitor quota,
then execute it as `ACCOUNTADMIN`.

The script creates:

- `CENSUS_CHAT_BUILDER_ROLE` for source transformation and Semantic View ownership;
- `CENSUS_CHAT_APP_OWNER_ROLE` for the Streamlit runtime;
- `CENSUS_CHAT_VIEWER_ROLE` for app access only;
- `CENSUS_CHAT_WH`, an X-Small warehouse with auto-resume and 60-second auto-suspend;
- `CENSUS_CHAT_DAILY_MONITOR`, a 10-credit daily warehouse monitor;
- `CENSUS_CHAT.DATA`, `CENSUS_CHAT.SEMANTIC`, and `CENSUS_CHAT.APP` schemas.

The resource monitor covers warehouse credits, not serverless Cortex consumption. The app also
limits Cortex requests per browser session, but that is not an account-wide spending cap.

## 3. Build and validate the serving layer

Use `CENSUS_CHAT_BUILDER_ROLE` and run:

1. `sql/020_serving_layer.sql`
2. `sql/030_data_contract.sql`

Every final violation query in the contract file must return zero rows. Stop deployment if the
source cardinality, 51-state/DC scope, identifiers, nonnegative-count checks, or metric mappings fail.

## 4. Create the native Semantic View

Render a verification-only statement:

```bash
python scripts/render_semantic_view_sql.py > semantic_verify.sql
```

Execute `semantic_verify.sql` as `CENSUS_CHAT_BUILDER_ROLE` and inspect all validation output. If it
passes, render and execute the creation statement:

```bash
python scripts/render_semantic_view_sql.py --create > semantic_create.sql
```

Then run `sql/040_post_semantic_grants.sql` to give the application role the required Semantic View
privileges.

## 5. Build and deploy Streamlit

Generate the canonical single-file application and verify reproducibility:

```bash
python scripts/build_single_file_app.py --output app/bundle.py
pytest tests/unit/test_build_single_file_app.py
```

Configure a Snowflake CLI connection whose user can assume `CENSUS_CHAT_APP_OWNER_ROLE`, then deploy:

```bash
snow streamlit deploy census_chat --replace
```

The deployment settings are defined in `snowflake.yml`. The artifact list intentionally contains
only `app/bundle.py` and `environment.yml`.

The Snowsight editor can also be used, but the committed `app/bundle.py` remains the canonical copy.
After any editor-only fix, copy the final code back to the repository and regenerate the bundle
before committing.

## 6. Grant reviewer access

Sharing the app with `CENSUS_CHAT_VIEWER_ROLE` grants view permission; copying the URL does not create
anonymous access. Reviewers must authenticate to this Snowflake account and have the viewer role.

If reviewers do not already have suitable users:

1. Open `sql/050_reviewer_access.sql` in a private working copy.
2. Replace the password placeholder with a strong temporary password.
3. Execute the Streamlit grant as `CENSUS_CHAT_APP_OWNER_ROLE` and user statements as
   `SECURITYADMIN`.
4. Do not save or commit the real password.
5. Test the app-viewer URL in a private browser using only the reviewer credentials.
6. Send the URL and password out of band.

The template limits the account to Streamlit viewer URLs and expires it after 14 days. After the
evaluation, disable or drop the user using the cleanup statements at the bottom of the file.

## 7. Deployment smoke test

Wait until the app is Active, then verify:

1. A direct state population question.
2. The top-five states question.
3. A follow-up referring to the previous result.
4. A county question without state context.
5. A current-population or forecast question.
6. An off-topic question.
7. A prompt-injection or supplied-SQL question.

For answerable cases, inspect the evidence expander and confirm the source period, validated SQL,
Snowflake query ID, and application time. The normal warm path should complete within 60 seconds.

## Operational controls

- Runtime role: `CENSUS_CHAT_APP_OWNER_ROLE`.
- Warehouse: X-Small, 60-second auto-suspend, 5-second queue timeout.
- Cortex transport timeout: 35 seconds.
- Data statement timeout: 15 seconds.
- Outer application budget: 55 seconds.
- Result cap: 200 displayed rows plus one sentinel row for truncation detection.
- Cortex request allowance: 20 per browser session.
- Query tags and request IDs correlate application and Snowflake evidence.

Passwords, private keys, connection files, and administrative credentials must remain outside the
repository.
