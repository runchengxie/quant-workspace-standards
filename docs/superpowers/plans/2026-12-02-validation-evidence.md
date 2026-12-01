# Local validation evidence implementation plan

> Execute in the isolated standards task worktree; retain runtime evidence outside source. Parent coordinates cross-repository adoption.

**Goal:** Produce honest local command receipts for exact source combinations.

**Architecture:** Strict JSON plan, stdlib command execution and private external output. Existing owner gates decide test completeness; receipts never claim deployment.

**Spec:** [Design](../specs/2026-12-02-validation-evidence-design.md)

## Global constraints

- Python 3.11+ and Git only; no environment dump or shell evaluation.
- Sources and lock hashes must remain clean/unchanged to validate.
- Never overwrite an output directory or write results into a source checkout.
- Public docs contain no personal concrete paths, private data or credentials.

## Tasks

- [x] Add synthetic tests for success/failure/skips, source and lock drift, timeout, missing executable, invalid input and retained output safety. Observe failure before implementation.
- [x] Implement `scripts/validation-receipt.py --manifest PATH --output NEW_DIRECTORY` with `validation-plan.v1` and `validation-receipt.v1`.
- [x] Add bilingual usage, scope limits, version-combination and recovery-evidence documentation; link from README and documentation guide.
- [x] Run complete maintenance Python tests, documentation checker tests and whitespace checks; inspect the public diff.
- [ ] Commit, record final-source validation, verify destination, push and open the standards PR. Parent owns final review and merge.

## Review focus

- Optional failures are visible and must never be described as a complete pass.
- Endpoint identity checks do not prove installed environment provenance or absence of transient edits.
- Timeout handling stops the direct child; checked commands must own descendants.
- Unfinished/failed-storage receipts do not establish validation.
- Synthetic recovery never implies live activation or authorizes retirement.
