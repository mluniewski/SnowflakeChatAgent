# Architecture

## Design objective

I wanted the language model to help interpret analytical questions without becoming the security or
factual authority. The application therefore treats Cortex Analyst as an untrusted query planner.
The semantic layer defines what can be asked, the SQL policy decides what can be executed, and the
executed Snowflake result is the source of every displayed number.

```text
Streamlit UI
  - chat messages and bounded session history
  - example questions and transparent evidence
          |
          v
Question policy
  - input bounds
  - domain, ambiguity, unsupported-period, and unsafe-request checks
          |
          v
Cortex Analyst <---- Native Semantic View
  - natural language to SQL     - approved dimensions and metrics
  - multi-turn interpretation   - synonyms and aggregation rules
          |
          v
SQL policy
  - one SELECT/CTE statement
  - exact relation allowlist
  - comment normalization
  - result-row cap
          |
          v
Snowpark execution
  - least-privileged owner role
  - query tag and statement timeout
          |
          v
Grounded formatter
  - answer derived from returned rows
  - source period, warnings, SQL, query IDs, and timing
```

## Why Cortex Analyst

This is a structured analytics problem, so Cortex Analyst and a native Semantic View are a better
fit than document RAG or a vector database. Rebuilding general text-to-SQL in the assignment window
would also have reduced the time available for data semantics, safety, failure handling, and tests.

Using a managed model does not remove the application responsibilities. My implementation owns:

- the curated Census schema and metric definitions;
- supported and unsupported scope;
- ambiguity handling and conversation state;
- validation and execution of generated SQL;
- answer grounding and evidence;
- timeouts, result limits, error mapping, and tests.

I called Cortex Analyst directly instead of using a general Cortex Agent because the application
has one structured-data tool and one narrow domain. The resulting request path is easier to inspect,
test, and defend. A broader agent would become useful if the product also needed document search,
multiple semantic domains, or external actions.

## Data layer

The Marketplace database is treated as an immutable source. The application database contains:

- `CENSUS_CHAT.DATA.METRIC_CATALOG`, documenting the supported Census variables;
- `CENSUS_CHAT.DATA.POPULATION_CBG_SERVING`, the curated single-grain population mart;
- `CENSUS_CHAT.SEMANTIC.CENSUS_POPULATION`, the native Semantic View used by Analyst;
- `CENSUS_CHAT.APP.CENSUS_CHAT`, the Streamlit application.

The serving mart stays at Census Block Group grain. State, county, and US answers aggregate those
rows at query time. This avoids a mixed-grain table where a missed geography filter could sum CBG
and pre-aggregated rows together.

Only metrics with reviewed Census meanings and aggregation behavior are exposed. The initial scope
uses additive population counts and a ratio of summed counts. CBG medians are excluded because they
cannot be safely summed or averaged into higher-geography medians.

## Conversation context

The active browser session stores display messages and Cortex Analyst history separately. Analyst
receives chronological `user` and `analyst` messages, including bounded executed-result context for
follow-ups such as “Which of those five is smallest?”

History is limited by turn count and text size to control latency and request size. The current
design preserves context within one browser session; durable storage across refreshes, devices, or
users is intentionally deferred.

## SQL security boundary

Model instructions are useful for behavior but are not the security boundary. Generated SQL must
pass all of the following checks:

1. Exactly one statement.
2. A `SELECT` or `WITH` query only.
3. Exact, fully qualified references to approved application relations.
4. No DDL, DML, `CALL`, procedures, stages, metadata schemas, external functions, or session
   changes.
5. No arbitrary comments. One exact trailing Cortex provenance annotation is accepted only with a
   structurally valid request UUID and is stripped before validation and execution.
6. A server-side outer row limit.

The Streamlit owner role has only the warehouse, Cortex Analyst, Semantic View, and serving-object
privileges needed by the app. It has no administrative or write access. Queue, statement, Analyst,
and outer request deadlines prevent a single request from consuming the full interaction budget.

## Response grounding

The application does not use model prose as the numeric answer. After a query passes policy and
executes successfully, the formatter builds the answer from returned column names and rows. The UI
also displays the source period and exposes the validated SQL and Snowflake query ID for review.

If Analyst returns no executable SQL, the query is unsafe, no rows match, or a dependency times out,
the app returns a stable explanation and preserves the conversation. It never converts a plausible
model statement into an unverified Census fact.

## Deployment and access

Streamlit in Snowflake keeps the UI, model invocation, and data access inside Snowflake. This avoids
external secrets and hosting cost, but reviewers must authenticate to the Snowflake account.

The repository defines separate builder, app-owner, and viewer roles. The temporary reviewer user is
restricted to app-viewer URLs through `ALLOWED_INTERFACES = ('STREAMLIT')`, receives only the viewer
role, and expires after 14 days. Credentials are created and distributed outside Git.

## Deliberate tradeoffs

- Session context is not durable.
- The metric catalog is intentionally narrow instead of exposing thousands of ACS fields.
- City and ZIP queries are not supported without an authoritative crosswalk.
- ACS margins of error are disclosed but not propagated.
- The deployed live sample validates the vertical slice but is not a load test or broad semantic
  accuracy study.
- Streamlit editor cold starts can be slower than warm requests.

These choices kept the 12-hour implementation focused on a correct, testable, and explainable path
through the required data.

## Alternative considered

If Cortex Analyst had been unavailable in the trial account, my fallback was a small structured
planner using a Snowflake AI function. The model would return an allowlisted plan containing metric,
geography, filters, ordering, and limit; application code would compile that plan into parameterized
SQL. I did not need this fallback because Cortex Analyst worked in the target account.
