# Reflection

## Development process

I started by identifying the risks that could invalidate the solution early: the Marketplace schema
and data period, Cortex Analyst availability, Census aggregation semantics, and reviewer access. I
validated those before investing in UI details.

I then built a narrow end-to-end slice: curated Census data, one native Semantic View, direct Cortex
Analyst integration, generated-SQL validation, Snowpark execution, and a Streamlit response. I kept
the deterministic logic outside the UI so it could be tested locally without consuming Snowflake
credits.

This order exposed two important issues. First, the original geography join could have made a US
total include territories while the state result excluded them. I changed the serving layer to an
explicit 50-state-plus-DC scope and added a 51-row contract. Second, Cortex Analyst appends a
trailing provenance comment to generated SQL. Rejecting every comment blocked valid queries, so I
implemented a narrow normalizer for exactly one annotation with a valid request UUID while retaining
the fail-closed behavior for all other comments.

## Architectural decisions

### Cortex Analyst as a component, not the application

I chose Cortex Analyst because the core language task is natural-language-to-SQL over structured
Snowflake data. Reimplementing text-to-SQL would not have improved the submission as much as
investing in the semantic model, safety controls, grounding, ambiguity behavior, and tests.

The application still owns the important production boundaries. It defines the supported domain,
bounds conversation history, validates every generated query, executes with least privilege, and
builds numeric answers only from returned rows. Analyst's interpretation is visible as evidence but
is not treated as a verified fact.

### Curated single-grain serving layer

The source share contains many cryptic ACS fields. I exposed only a small catalog whose meanings,
universes, and aggregation rules I reviewed. The mart remains at Census Block Group grain, and
higher geographies are aggregated at query time. This makes accidental cross-grain double counting
structurally less likely and keeps the SQL allowlist small.

The current scope supports total, sex, selected race, Hispanic or Latino population counts, and
female share. I excluded metrics I could not aggregate honestly, such as a state median derived from
CBG medians.

### Streamlit in Snowflake

Streamlit in Snowflake kept deployment, data access, and Cortex calls within one security boundary
and avoided external hosting and API costs. The tradeoff is authenticated reviewer access. I created
separate builder, app-owner, and viewer roles, and included a short-lived reviewer-user template that
can access only Streamlit viewer URLs.

## Data correctness

The Marketplace objects used by this deployment are the SafeGraph 2020 release representing
2016–2020 ACS 5-year estimates. The serving layer maps these reviewed fields:

- `B01001e1`: total population;
- `B01001e2` and `B01001e26`: male and female population;
- `B02001e2`, `B02001e3`, and `B02001e5`: selected race counts;
- `B03003e3`: Hispanic or Latino population.

GEOIDs and FIPS values remain strings, negative ACS sentinel values become `NULL`, and percentages
use ratios of summed counts. The source joins are one-to-one at CBG grain, the live data-contract
query returned zero violations, and the deployed top-five result matched manually reviewed SQL.

I label answers as estimates for their collection period rather than current or exact population.
I also disclose that summed CBG values can differ from separately published higher-geography ACS
estimates and that margins of error are not propagated.

## Guardrails and graceful degradation

The security model does not depend on a prompt. The application combines deterministic question
policy, a constrained Semantic View, a single-statement SQL parser, an exact relation allowlist,
least-privileged execution, row limits, and timeouts.

Ambiguous county questions ask for state context. Current population, forecasts, unsupported years,
ZIP codes, cities, and unrelated topics explain the available scope. Empty results, Analyst
failures, query errors, unsafe SQL, and initialization failures return stable user-facing messages
with request IDs instead of stack traces or invented values.

The weakest area is informal place-name handling. Misspellings, local nicknames, and references that
become ambiguous after history truncation may still need a clarification turn.

## Testing approach

I used four layers:

1. Unit tests for policies, history management, parsing, result formatting, and errors.
2. Mocked Analyst and Snowflake boundaries for dependency and integration behavior.
3. SQL data contracts for the deployed serving layer.
4. Live result-equivalence and multi-turn smoke checks.

The local suite completed with 84 tests plus 5 parameterized subtests and 89.21% core line coverage.
Ruff lint and format checks passed. The live top-five question completed in 3.67 seconds, and its
contextual follow-up completed in 6.71 seconds. I kept the live sample intentionally small to limit
trial-account usage, so I do not present it as a broad model-accuracy study.

The main testing tradeoff was prioritizing deterministic safety and failure behavior over load
testing and large live evaluation sets. Exact generated SQL is not used as the correctness oracle;
normalized results are compared with canonical SQL because several query forms can be equivalent.

## What I would improve

In priority order:

1. Propagate ACS margins of error and show uncertainty with every estimate.
2. Expand the held-out live evaluation set and run it automatically when the Semantic View changes.
3. Add an authoritative place/city and ZIP crosswalk with explicit allocation rules.
4. Persist structured conversation state with retention and privacy controls.
5. Add account-wide rate limits, richer telemetry, alerts, and concurrent-user load tests.
6. Expand the metric catalog through a reviewed generation pipeline rather than manual mappings.
7. Test cold starts, mobile layout, and accessibility more systematically.

I would keep the current narrow supported scope until those additions could be tested and explained
with the same level of confidence.

## Known failure modes

- Trial-account expiry or credit exhaustion can make the demo unavailable.
- Warehouse and Streamlit cold starts can be slower than measured warm requests.
- Consecutive ACS 5-year releases overlap and should not be described as ordinary annual changes.
- County names are not unique without state context.
- Long conversations are truncated by policy and can make older references ambiguous.
- Marketplace database naming can differ when another account imports the listing; the discovery
  script must be run before deployment.

## Use of AI coding tools

I used Codex to challenge the architecture, assist with implementation and test scaffolding, and
review current Snowflake product behavior. I manually reviewed security-sensitive code, Census
variable mappings, generated SQL, test expectations, and deployment behavior.

AI-assisted work was treated like any other external contribution: useful for speed, but not trusted
without verification. The geography-scope correction and strict handling of Cortex's provenance
comment are examples where review of the generated implementation changed the final design.
