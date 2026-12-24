# Spec Delta

## MODIFIED Requirements

### Requirement: The stdio wrapper proxies to HTTP only

The stdio entrypoint SHALL read `TALIPOT_URL` and `TALIPOT_API_KEY` from the
environment, proxy MCP calls to `/mcp`, and never connect directly to PostgreSQL,
storage, or application internals.

#### Scenario: Stdio client starts

- **WHEN** a local MCP client starts the stdio wrapper with the required Talipot environment
- **THEN** the wrapper proxies tool discovery and calls over HTTP using the bearer key

#### Scenario: API key is passed on the command line

- **WHEN** a client supplies the API key through process arguments instead of the environment
- **THEN** the wrapper does not accept or log the argument as a credential

#### Scenario: Legacy environment variables are supplied

- **WHEN** a client supplies only `RAG_BRAIN_URL` or `RAG_BRAIN_API_KEY`
- **THEN** the wrapper fails with a missing Talipot configuration error and does not start
