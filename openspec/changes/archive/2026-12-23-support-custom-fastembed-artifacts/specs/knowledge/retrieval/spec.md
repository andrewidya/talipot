# Spec Delta

## ADDED Requirements

### Requirement: Query embedding uses the verified profile

The query embedding runtime SHALL use the same verified `multilingual-e5-small`
profile and dimension `384` as ingestion.

#### Scenario: Query embedding uses the verified profile

- **WHEN** a search request creates a query vector
- **THEN** the runtime uses the verified `multilingual-e5-small` artifact with dimension `384` and the `query: ` prefix
