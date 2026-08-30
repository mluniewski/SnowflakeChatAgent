# US Census Population Agent

Author: Mateusz Łuniewski

This project is my submission for the Snowflake Applied AI candidate homework. It is a
data-grounded chat application that answers questions about US population estimates using the
required SafeGraph US Open Census Marketplace dataset.

I used Cortex Analyst for natural-language-to-SQL and Streamlit in Snowflake for the web interface.
The application adds the controls needed around the model: a curated semantic layer, bounded
conversation context, generated-SQL validation, least-privileged execution, deterministic answers,
timeouts, and graceful failure handling. It does not require an external model API or hosting
provider.

## Running demo

- Viewer URL:
  <https://app.snowflake.com/streamlit/us-east-1/ejc09664/#/apps/nngdjhz6wgfir7a6perr>
- Authentication: Snowflake sign-in is required. Reviewer credentials are supplied separately and
  are never stored in this repository.
- Account region: AWS US East 1.
- Data period: 2016–2020 American Community Survey (ACS) 5-year estimates.

Example questions:

- Which five states have the largest population estimates?
- Compare the population estimates of California and Texas.
- Which three counties in New York have the largest population estimates?
- What percentage of California's modeled population is female?
- Which of those states has the smallest population estimate?

The fifth example is a follow-up and demonstrates conversation context.

## Supported scope

The current semantic model supports total, male, female, White-alone, Black-alone, Asian-alone,
and Hispanic or Latino population estimates, plus female share. Supported geographies are the
United States, the 50 states and District of Columbia, counties when a state is specified, and
exact Census Block Group GEOIDs.

The app deliberately does not claim to provide current population, forecasts, annual comparisons,
ZIP-code results, city rollups, or formal ACS margin-of-error propagation. It asks for clarification
when a county name is missing its state and explains the available coverage when a reasonable
question cannot be answered.

## Architecture

```text
Reviewer
  -> Streamlit in Snowflake
  -> deterministic input and scope guardrails
  -> Cortex Analyst + native Snowflake Semantic View
  -> generated-SQL policy
       one read-only statement
       fully qualified relation allowlist
       row and time limits
  -> least-privileged Snowpark execution
  -> deterministic answer built from executed rows
```

Cortex Analyst proposes an interpretation and query; it is not the source of the displayed numeric
answer. Every generated query is validated before execution, and the executed Snowflake rows are
formatted deterministically. The UI exposes the validated SQL, query ID, Cortex request ID, source
period, and timing in an evidence expander.

Conversation history is stored in the active Streamlit session and sent to Cortex Analyst in its
expected `user`/`analyst` format. Both turn count and text size are bounded. A new-conversation
control clears the state. Persistence across browsers or devices is outside the submitted scope.

More detail and the design tradeoffs are in [ARCHITECTURE.md](ARCHITECTURE.md).

## Data grounding

The serving layer is built from SafeGraph's 2020 release of ACS 5-year Detailed Table data at
Census Block Group grain. It contains 239,780 unique CBG rows covering 50 states, District of
Columbia, and 3,143 counties.

Important modeling decisions:

- GEOIDs and FIPS codes remain strings so leading zeroes are preserved.
- Documented negative ACS sentinel values are converted to `NULL` before aggregation.
- State, county, and US results are sums of the same CBG-grain estimates, avoiding mixed-grain
  double counting.
- Percentages use ratios of summed numerators and denominators.
- Non-additive values such as medians are not rolled up from CBG rows.
- Results are labeled as 2016–2020 ACS 5-year estimates, not live or exact 2020 counts.

Summed CBG values can differ from separately published ACS estimates at higher geography levels.
That limitation, along with the lack of margin-of-error propagation, is disclosed in the app.

## Guardrails and failure behavior

- Clearly off-topic, unsafe, current/forecast, unsupported-year, ZIP-code, city, and neighborhood
  questions are handled before query generation.
- Generated SQL is restricted to one `SELECT`/`WITH` statement over exact approved relations.
- DDL, DML, `CALL`, stages, metadata access, external functions, multiple statements, and arbitrary
  comments are rejected.
- The exact trailing Cortex Analyst provenance annotation is normalized only when it contains a
  structurally valid request UUID; other comments remain blocked.
- Analyst, warehouse-queue, statement, and outer request deadlines keep normal requests within the
  assignment's 60-second target.
- Empty results, unsafe SQL, timeouts, dependency failures, and initialization errors return stable
  user-facing messages with request IDs rather than stack traces or invented answers.

## Verification results

Local verification:

- 84 tests plus 5 parameterized subtests passed.
- Core line coverage: 89.21%.
- Ruff lint and format checks passed.
- The deterministic single-file deployment artifact compiled and matched a fresh build.
- The live data-contract query returned zero violations.

Representative deployed checks:

| Case | Result | Application time |
| --- | --- | ---: |
| Five largest states | Five executed rows matching canonical SQL | 3.67s |
| Contextual follow-up | Pennsylvania, 12,794,885 | 6.71s |
| Orange County without state | Asked for state context | deterministic path |
| Weather question | Refused as off-topic | deterministic path |
| Prompt containing `DROP TABLE` | Refused before Cortex/SQL execution | deterministic path |

These measurements verify the deployed vertical slice; they are not presented as a load test or a
statistically significant model-accuracy benchmark. See [TESTING.md](TESTING.md) for the test
strategy and remaining gaps.

## Repository layout

```text
app/                  Streamlit entry point and generated deployment bundle
src/census_agent/     Agent orchestration, policies, clients, and formatting
semantic/             Native Semantic View YAML and metric catalog
sql/                  RBAC, source discovery, serving layer, contracts, and access
scripts/              Deterministic bundle and Semantic View deployment helpers
evals/                Version-controlled behavioral evaluation cases
tests/                Unit, integration-style, policy, and evaluation tests
.github/workflows/    Continuous integration
```

## Local verification

Python 3.11 or newer is required.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
ruff check app scripts src tests
ruff format --check app scripts src tests
pytest --cov=src/census_agent --cov-report=term-missing --cov-fail-under=80
python scripts/build_single_file_app.py --output app/bundle.py
```

The tests use mocked Snowflake boundaries and do not require account credentials.

## Snowflake deployment

The deployment sequence and least-privilege roles are documented in
[SNOWFLAKE_RUNBOOK.md](SNOWFLAKE_RUNBOOK.md). In summary:

1. Discover and verify the Marketplace objects with `sql/010_discover_source.sql`.
2. Run `sql/001_setup.sql`, `sql/020_serving_layer.sql`, and `sql/030_data_contract.sql` in order.
3. Render and create the native Semantic View with `scripts/render_semantic_view_sql.py`.
4. Apply `sql/040_post_semantic_grants.sql`.
5. Build `app/bundle.py` and deploy the Streamlit project with Snowflake CLI or the Snowsight
   editor.
6. If reviewers do not already have account users, create the temporary Streamlit-only identity
   from `sql/050_reviewer_access.sql` and test the viewer URL in a private browser.

Passwords and privileged account credentials must never be committed. The reviewer-access template
expires the temporary user after 14 days and includes cleanup statements.

## Additional documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — design choices, boundaries, and alternatives.
- [TESTING.md](TESTING.md) — test strategy, evaluation cases, and observed results.
- [SNOWFLAKE_RUNBOOK.md](SNOWFLAKE_RUNBOOK.md) — reproducible account setup and deployment.
- [REFLECTION.md](REFLECTION.md) — development process, tradeoffs, and improvements I would make.
