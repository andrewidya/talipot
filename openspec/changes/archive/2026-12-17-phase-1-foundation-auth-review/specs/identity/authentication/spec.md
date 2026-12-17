# Spec Delta

## ADDED Requirements

### Requirement: Production authentication configuration fails closed
The system MUST refuse to start in production when required authentication secrets,
database configuration, API origins, or credentialed CORS origins are missing,
development defaults, unsafe, or untrusted.

#### Scenario: Missing production secret
- **WHEN** the application starts with production mode and a development or missing session secret
- **THEN** startup fails before serving requests

#### Scenario: Unsafe production origin
- **WHEN** production configuration contains a wildcard, non-HTTPS external API origin, or an origin outside the trusted allowlist
- **THEN** startup fails and no credentialed request is served

### Requirement: Authentication inputs and public work are bounded
The system MUST enforce maximum sizes and abuse limits for login and invitation acceptance inputs without revealing account or invitation existence.

#### Scenario: Oversized authentication input
- **WHEN** a public authentication request exceeds a configured input limit
- **THEN** the system rejects it before expensive password work and creates no session

#### Scenario: Repeated invitation acceptance attempts
- **WHEN** repeated public acceptance attempts exceed the configured abuse limit for an IP, token, or invited identity
- **THEN** the system returns a retryable generic error and performs no membership or session mutation

### Requirement: Authenticated client transitions clear prior identity state
The console MUST clear session-bound secrets and tenant-sensitive cached data when a session expires, a user signs in, or an invitation acceptance establishes a new session.

#### Scenario: Authenticated request receives 401
- **WHEN** an authenticated mutation receives a `401` response
- **THEN** the console clears the in-memory CSRF token, removes prior session-sensitive cache, and redirects to sign-in

#### Scenario: User changes identity
- **WHEN** a login or invitation acceptance succeeds after another session was previously loaded
- **THEN** the console does not render tenant data or authorization controls from the previous identity

### Requirement: Invitation bearer values are not retained by browser infrastructure
Invitation preview and acceptance responses MUST be non-cacheable and MUST prevent the one-time invitation value from being propagated through referrers or retained in the visible application URL after it is consumed.

#### Scenario: Invitation page loads
- **WHEN** a browser requests an invitation preview or acceptance page
- **THEN** the response uses `Cache-Control: no-store` and an appropriate referrer policy

#### Scenario: Invitation is accepted
- **WHEN** invitation acceptance succeeds
- **THEN** the console replaces the invitation URL before navigating to authenticated workspace content
