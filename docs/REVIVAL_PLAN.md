# Revival Plan

Project: `secondhand-marketplace`

## Objectives

1. Harden password recovery and AI service boundaries.
2. Make AI classification deterministic, maintainable and testable.
3. Establish a single design system across the marketplace.
4. Preserve existing API contracts and marketplace functionality.

## Engineering constraints

- Backend: Python 3.11+, FastAPI, SQLAlchemy and Pydantic Settings.
- Frontend: Next.js 16 App Router, React 19, TypeScript and Lucide React.
- Preserve existing route signatures, response models, environment variable names and public exports unless explicitly migrated.
- Prefer standard-library solutions and existing dependencies.
- Keep security decisions server-side. Never rely on frontend validation alone.

## Phase 1 — Password recovery hardening

Priority: P0

### Reset tokens

- Generate each reset token using `secrets.token_urlsafe(32)`.
- Store only a cryptographic digest of the token. Never persist the raw token in application tables.
- Enforce expiration and single-use redemption using an atomic database operation.
- Invalidate previous outstanding tokens when issuing a replacement.
- Return equivalent public responses for registered and unregistered email addresses.
- Preserve existing password hashing and validation requirements.

### Reset link origin

- Construct `reset_link` using the configured CORS-origin whitelist.
- Accept only exact, explicitly configured origins after consistent normalization of scheme, hostname and port.
- Reject wildcards, credentials, paths, query strings, fragments and malformed origins.
- Require HTTPS outside explicitly configured local development.
- Never derive a trusted origin from arbitrary `Host`, forwarded headers or request parameters.
- Use a configured trusted frontend origin when the request origin is absent or untrusted. Fail closed if none is available.
- Build the reset path server-side and encode the token as a query parameter.

### Logging and mock email

- Never write raw tokens, token digests or complete reset links to stdout, stderr, application logs or `audit_logs`.
- Redact sensitive query parameters from access logs, exception reports and request tracing.
- Record only non-sensitive event metadata, such as event type, timestamp and outcome.
- Gate mock email behavior explicitly behind `mock_emails_enabled`.
- Default mock email delivery to disabled. Prohibit it in production.
- When enabled in development or tests, expose mock messages only through an isolated, access-controlled delivery sink. Never print them.
- Never include reset tokens or links in public API responses.

### Acceptance criteria

- Reset tokens are unpredictable, expiring and single-use.
- Reset links always target an approved frontend origin.
- No reset secret appears in captured logs or audit records.
- Disabling mock emails prevents all mock delivery and disclosure.

## Phase 2 — AI service boundary protection

Priority: P0

Target: `backend/app/services/ai.py`

### Local image handling

- Resolve local images against a configured, trusted upload directory.
- Accept only application-owned image references, not arbitrary filesystem paths.
- Reject absolute paths, traversal components, malformed encodings and unsupported schemes.
- Resolve symlinks and verify canonical containment within the upload directory before opening a file.
- Reject non-regular files and enforce image type and size limits.
- Avoid validation-to-open races by preventing untrusted modification of the storage boundary.

### SSRF prevention

- Prefer application-owned media identifiers over user-supplied remote URLs.
- Keep the AI inference endpoint exclusively in trusted server configuration.
- Disable arbitrary remote image fetching by default.
- If remote media is required, allow only explicitly approved HTTPS origins and ports.
- Reject credentials, malformed URLs and non-public destination addresses, including loopback, private, link-local, reserved and unspecified IPv4/IPv6 ranges.
- Validate all resolved addresses and ensure the actual connection uses an approved destination.
- Disable redirects or independently validate every redirect destination.
- Apply connection and read timeouts, response size limits and content-type validation.
- Return sanitized errors without revealing internal paths, network details or credentials.

### Acceptance criteria

- Invalid media references are rejected before filesystem access or outbound requests.
- Valid application-owned uploads continue to support AI classification.
- No user input can override the configured inference endpoint.
- AI failures degrade gracefully without blocking manual listing creation.

## Phase 3 — Data-driven AI classification

Priority: P1

Target: `ai-service/main.py`

### Refactor

- Consolidate classification heuristics into an ordered `CATEGORY_RULES` collection.
- Keep each rule declarative: existing category identifier, matching terms and any required exclusions or weights.
- Extract shared normalization and matching logic into small, pure functions.
- Preserve existing category identifiers, response fields, confidence semantics and fallback behavior.
- Define deterministic precedence and tie-breaking rules.
- Keep classification logic independent of HTTP handlers and external services.
- Document how to add a category without introducing branching logic.

### Acceptance criteria

- Existing representative inputs retain their expected classifications.
- Ambiguous inputs produce deterministic results.
- Unknown and empty inputs follow the documented fallback contract.
- Adding a category requires a rule and corresponding tests, not a new conditional chain.

## Phase 4 — Regression test suites

Priority: P1

Use `pytest`, existing fixtures and isolated test dependencies. Do not require live email delivery, external network access or production data.

| Proposed suite | Required coverage |
| --- | --- |
| `backend/tests/test_auth_reset_security.py` | Token generation, digest storage, expiration, replay prevention, origin whitelist, mock email gating and account enumeration resistance |
| `backend/tests/test_auth_reset_logging.py` | Captured stdout, stderr, application logs, failure paths and persisted `audit_logs` contain no reset secrets |
| `backend/tests/test_ai_security.py` | Upload containment, symlink handling, invalid references, destination policy, redirects, timeouts and response limits |
| `backend/tests/test_ai_service.py` | Valid uploads, inference contract, unavailable service and sanitized errors |
| `ai-service/tests/test_category_rules.py` | Rule coverage, normalization, precedence, ties, exclusions, unknown inputs and regression fixtures |

- Use temporary directories and isolated databases for filesystem and persistence tests.
- Mock outbound transports and DNS resolution at the service boundary.
- Assert rejected requests produce no unintended I/O.
- Verify behavior rather than private implementation details, except for explicit security invariants.
- Add appropriate service-local test dependencies if the AI service does not already provide them.

## Phase 5 — Design system adoption

Priority: P2

- Establish root `DESIGN.md` as the normative visual and interaction specification.
- Establish root `tokens.json` as the canonical source of design values.
- Map tokens to semantic CSS custom properties shared across frontend components.
- Implement Clean Editorial Light and Slate Dark without duplicating palette values in components.
- Standardize typography, spacing, radii, controls, cards and navigation.
- Remove decorative emoji, glassmorphism and inconsistent local styling.
- Implement loading, empty, error and success states for every asynchronous surface.
- Validate responsive layouts, keyboard navigation and WCAG 2.1 AA contrast in both themes.

## Verification

Run from each respective directory:

```sh
# backend/
python -m pytest
python -m ruff check .

# ai-service/
python -m pytest

# frontend/
npm run lint
npm run build

# repository root
python -m json.tool tokens.json > /dev/null
```

## Release gates

- All P0 security requirements and regression tests pass before release.
- Existing authentication, listing, image upload and classification contracts remain compatible.
- Required database migrations are reviewed and reversible without restoring insecure token storage.
- Both themes pass accessibility and boundary-state review.
- CI checks pass with no new lint or build failures.
- Production configuration disables mock emails and uses explicit trusted origins.
