# Local validation evidence design

## Intent

Make local quality results reviewable for an exact cross-repository source combination without adding private CI expenditure or claiming deployment readiness from source tests.

## Approach

Use a small standalone Python/Git command runner with a strict JSON plan. This reuses existing local gates and their exit status. A prose-only checklist cannot capture actual outcomes; a new CI service would add account and operational dependencies. The selected implementation therefore remains stdlib-only and opt-in.

## Contract and boundaries

- `validation-plan.v1` names absolute source checkouts, their relative dependency locks, and required/optional command arrays with working directories and timeouts.
- A fresh external output directory receives a private receipt and stdout/stderr per check. Existing outputs are preserved.
- Compare full revisions, dirty states and lock hashes before/after. Clean, unchanged sources and all required commands passing yield `validated`; otherwise retain `candidate` with blockers.
- Preserve explicit skips and optional failures. Exit zero means the declared scope passed; it does not infer no test skips, installed dependency identity, production activation or complete recovery.
- Bind the exact original plan and tool hash; retain the parsed plan for reproduction. No environment dump, shell evaluation, remote writes or credential discovery.
- Documentation defines candidate, validated and separately observed deployed combinations, plus synthetic/live recovery evidence and retention limits.

## Validation

Synthetic repositories cover pass/fail, skips, missing tools, timeout, dirty inputs, lock and clean commit drift, invalid plans and output preservation. Run all existing maintenance-tool tests, documentation-link tests and whitespace checks.

## Scope excluded

No service supervisor, credential transport, binary/package attestation, data rollback engine, deployment runner, automatic hook installation, remote CI or generic test-report parser. Repository gates remain authoritative for completeness and test skips.
