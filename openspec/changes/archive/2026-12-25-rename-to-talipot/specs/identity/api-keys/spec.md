# Spec Delta

## MODIFIED Requirements

### Requirement: API key secrets use the approved format and storage policy

Every key SHALL use `tlpt_<prefix>_<secret>`, where the prefix is 8 to 12 random
alphanumeric characters and the secret is 32 random bytes encoded as unpadded
Base64URL. Only a lookup-safe prefix and an Argon2id hash of the complete token
SHALL be persisted.

#### Scenario: Key secret is created

- **WHEN** an authorized key creation succeeds
- **THEN** the returned secret matches the `tlpt_` format and the database contains no recoverable full secret

#### Scenario: Key response is reused

- **WHEN** a client later reads or lists the key
- **THEN** the response contains the prefix and metadata but never the secret

#### Scenario: Secret contains a separator character

- **WHEN** a valid token contains `_` in its Base64URL secret segment
- **THEN** the parser treats it as part of the secret and verifies the complete token without truncation

#### Scenario: Legacy key is presented

- **WHEN** a client presents a key using the retired `rbk_` prefix
- **THEN** the system rejects it as unauthenticated and the client must create a new `tlpt_` key
