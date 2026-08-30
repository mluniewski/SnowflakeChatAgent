"""Typed internal failures mapped to stable user-facing responses."""


class CensusAgentError(Exception):
    """Base class for expected application failures."""


class AnalystUnavailableError(CensusAgentError):
    """Cortex Analyst could not return a usable response."""


class AnalystResponseError(CensusAgentError):
    """Cortex Analyst returned a malformed or unsupported response."""


class SqlPolicyError(CensusAgentError):
    """Generated SQL failed the application policy."""


class QueryExecutionError(CensusAgentError):
    """Snowflake could not execute a validated query."""


class QueryTimeoutError(QueryExecutionError):
    """A query exceeded its bounded execution time."""
