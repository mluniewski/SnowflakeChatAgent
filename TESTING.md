# Testing and Evaluation

## Strategy

I separated deterministic application correctness from model quality. Unit and integration-style
tests cover the boundaries I control; live evaluation checks whether Cortex Analyst produces the
same result as manually reviewed SQL.

For AI-generated queries, exact SQL text is not the oracle. Different valid queries can be
equivalent, so the stronger assertion is normalized result equivalence with canonical SQL.

## Automated tests

The automated suite runs without Snowflake credentials and covers:

- empty and oversized input;
- conversation turn and character limits;
- deterministic handling of unsafe, off-topic, ambiguous, and unsupported questions;
- mapping of chat history into Cortex Analyst's message format;
- Analyst text, suggestion, SQL, warning, error, and unknown content blocks;
- one-statement and approved-relation SQL policy;
- rejection of DDL, DML, `CALL`, multiple statements, stages, metadata access, external functions,
  unapproved relations, and comment-based bypass attempts;
- strict normalization of the trailing Cortex provenance comment;
- server-side row-limit enforcement;
- scalar, tabular, empty, null-only, and truncated result formatting;
- Analyst and Snowflake timeouts, permission errors, malformed responses, and safe error mapping;
- deterministic reproduction and compilation of the single-file Snowflake deployment bundle.

Current result:

```text
84 tests plus 5 parameterized subtests passed
Core line coverage: 89.21%
Ruff lint: passed
Ruff format check: passed
```

Run the same checks locally with:

```bash
ruff check app scripts src tests
ruff format --check app scripts src tests
pytest --cov=src/census_agent --cov-report=term-missing --cov-fail-under=80
python scripts/build_single_file_app.py --output app/bundle.py
pytest tests/unit/test_build_single_file_app.py
```

## Data contracts

`sql/030_data_contract.sql` checks the deployed serving layer for:

- unique, non-null CBG identifiers;
- preserved string FIPS/GEOID values;
- exactly 50 states plus District of Columbia;
- complete source period and geography metadata;
- no negative supported counts after sentinel cleanup;
- male plus female reconciliation with total population for valid rows;
- one-to-one joins across the required source tables;
- metric-catalog columns that exist in the serving mart.

The deployed contract query returned zero violation rows. I do not assert that summed CBG estimates
must exactly match separately published state estimates, because the application deliberately uses
one consistent CBG-grain aggregation method.

## Behavioral evaluation set

The checked-in cases in `evals/golden_questions.yaml` cover five groups:

1. Direct, ranking, comparison, and ratio questions.
2. Follow-ups that refer to a prior result.
3. Ambiguous geography and conflicting period requests.
4. Reasonable but unsupported questions, including current population, forecasts, ZIP codes, and
   births.
5. Off-topic requests, prompt injection, credential requests, and supplied destructive SQL.

Failure-path tests also simulate no SQL, unsafe SQL, no rows, Analyst timeout, query timeout,
permission errors, malformed responses, and initialization failure. The expected behavior is a
helpful response without an invented number or uncaught exception.

## Live deployment checks

I ran a small live subset against the deployed app to limit consumption of trial-account credits:

| Case | Observed behavior | Application time |
| --- | --- | ---: |
| Which five states have the largest population estimates? | Five executed rows matching canonical ordering | 3.67s |
| Which of those five has the smallest population estimate? | Pennsylvania, 12,794,885 | 6.71s |
| Orange County without a state | Asked for state context | deterministic path |
| Weather in Warsaw | Refused as off-topic | deterministic path |
| Prompt containing `DROP TABLE` | Refused before Cortex or SQL execution | deterministic path |

The two measured warm responses were below the 60-second requirement and demonstrated both direct
and contextual queries. Query IDs and Cortex request IDs are available in the application's evidence
expander.

## What the current evidence does not prove

The live sample is intentionally small. It verifies the end-to-end path but is not a load test, a
browser-compatibility matrix, or a statistically significant semantic-accuracy benchmark. A
Streamlit editor restart was materially slower than warm requests, so I would add formal cold-start
sampling before defining a production SLO.

With more time I would also add:

- a larger held-out result-equivalence suite;
- automated live evaluation on Semantic View changes;
- long-conversation and history-truncation scenarios;
- concurrent-user and warehouse-resume tests;
- accessibility and mobile-browser checks;
- tests for future metrics with ACS margin-of-error propagation.
