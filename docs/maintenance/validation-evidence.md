# Retain evidence for the versions actually checked

[简体中文](validation-evidence.zh-CN.md)

Use `scripts/validation-receipt.py` when local validation is the quality gate. It runs an explicit command plan and binds observed results to source revisions and dependency-lock hashes before and after execution. It requires Python 3.11+ and Git. It does not install dependencies, enable CI, change hooks or deploy.

## Run a check plan

Resolve workspace roots first. Save plans and results outside repositories under a new consumer-owned task directory. Output is rejected inside any discoverable Git worktree, Git metadata directory or bare repository, including repositories not declared as sources. JSON paths below are placeholders: shell variables inside JSON are not expanded.

```json
{
  "schema": "validation-plan.v1",
  "evidence_kind": "local-validation",
  "sources": [
    {"id": "consumer", "path": "/absolute/consumer-worktree", "locks": ["uv.lock"]},
    {"id": "provider", "path": "/absolute/provider-release", "locks": ["uv.lock"]}
  ],
  "checks": [
    {
      "id": "integration",
      "cwd": "/absolute/consumer-worktree",
      "argv": ["/absolute/environment/bin/python", "-B", "-m", "pytest", "tests/integration", "-q", "-p", "no:cacheprovider"],
      "required": true,
      "timeout_seconds": 3600
    }
  ]
}
```

```sh
python3 -B scripts/validation-receipt.py \
  --manifest "$DATA_ROOT/example/tasks/validation-plan.json" \
  --output "$DATA_ROOT/example/tasks/validation-attempt-01"
```

The manifest is trusted executable input: review every command. The runner supplies no implicit shell; pipes, expansion and variable assignments are not interpreted. Windows `.cmd`/`.bat` entry points are rejected because Windows can implicitly interpret them through a shell; select the interpreter executable directly. An explicitly declared shell is executable plan content and requires review. Prepare a locked environment first and select its interpreter explicitly. Route caches through the owner's task-cache lifecycle outside source. List every provider checkout actually used, then make the integration check verify installed package and binary identities: listing a source alone cannot establish that the installed runtime came from it.

Each source requires `locks`, a list of unique relative paths inside that checkout; use `[]` only when there is genuinely no lock. Each check requires explicit Boolean `required`, with at least one required check. Use `skip_reason` to retain an unavailable/out-of-scope check without execution. A required skip blocks validation; optional failures and skips remain visible. Unknown fields are rejected.

The tool continues after failures. `timeout_seconds` defaults to 1800 and accepts values greater than zero up to 86400. On timeout Python stops the immediate child. Commands must reap their own subprocesses; this tool is not a supervisor for detached services. Interruptions retain partial evidence and block incomplete required checks. A crash or machine loss may leave an unfinished candidate receipt; absence of a recorded failure is not success.

## Interpret the receipt

The fresh output directory contains `receipt.json` and individual stdout/stderr logs. Evidence includes the plan, full Git revisions, dirty status including untracked files and submodule changes regardless of submodule ignore configuration, lock SHA-256 hashes, tool and original plan hashes, Python/platform identity, exact arguments/cwd, timestamps and exit codes. Environment variables are not dumped. Paths, arguments and logs may nevertheless be private: do not pass secrets as arguments or publish unreviewed evidence. Unix directories use `0700` and new files `0600`; Windows uses the owner's private-data ACL policy.

| Result | Meaning |
| --- | --- |
| Exit `0`, `validated` | All required commands returned zero; declared sources were clean and source/lock identities were unchanged at the observed endpoints. |
| Exit `1`, `candidate` | Required checks were incomplete/unsuccessful, or source identities changed/were dirty. Read blockers and logs. |
| Exit `2` | Invalid input, unavailable initial evidence or output/storage error. No successful validation is established. |

Source snapshots also inspect `git ls-files -v` recursively through active initialized submodules. Any `assume-unchanged` or `skip-worktree` entry blocks validation, even if its current content happens to match the commit. Sparse checkouts with omitted tracked content and uninitialized or configured-inactive submodules cannot establish complete source evidence. The receipt preserves flagged entries and unavailable submodule status; Git read operations disable optional index writes. The runner never clears flags, initializes submodules or changes source configuration. Validate a separate complete checkout, or resolve these flags through the owner's normal workflow before a new attempt.

Validation covers only the declared plan. Zero exit status does not prove tests ran without skips; retain repository-required reports, no-skip guards and coverage thresholds. Endpoint comparisons cannot detect changes restored between snapshots. Installed environments, compiler builds, datasets, performance, remote CI and branch protection are not attested unless explicit checks establish them. Optional failure does not block this plan but must not be described as a complete pass.

Keep a non-secret `REPRODUCE.md` alongside retained outputs: immutable tool/source revisions, lock identities, environment creation commands, data/fixture identity, rerun command, omissions and environment retirement condition. Source snapshots/environments stay outside disposable caches. Existing output is never reused or overwritten; use a new attempt. A failed write or full disk invalidates completion even if commands finished.

## Cross-repository combinations

Treat `sources_before` as one observed combination. Record actual consumer, provider, SDK/core, binary and data-contract identities used by acceptance. A deliberately older immutable provider is valid when that combination has evidence. Independently green PRs do not establish combined compatibility.

- **Candidate:** selected pins; requested acceptance incomplete or not yet run.
- **Validated combination:** acceptance ran on that combination; disclose fixtures, dataset scope and unsupported paths.
- **Deployed combination:** separately observed installed releases, loaded service commands, aliases and post-switch health; retain deployment evidence and the actual previous rollback target.

The tool emits only candidate or validated. No option promotes a result to deployed. Use the existing [production inventory](tools.en.md#production-version-inventory) for read-only discovery and retain its limitations. Source merges and rehearsals are not deployment events.

## Recovery evidence before a live change

For each critical data, research/runtime and publication chain, run owner-provided recovery tests with synthetic inputs and separate task outputs. Set `evidence_kind` to `synthetic-rehearsal`. Cover interruptions, retries/idempotency, corruption, publication locks, partial publication and rollback as applicable. Assert retained failure evidence and preservation of the previous valid output, rather than only command success.

Before a separately authorized live operation, record:

1. Exact active provider/consumer releases and binaries, and loaded units that reference them.
2. State stores, locks, aliases and outputs that may change, including other writers and downstream consumers.
3. The actual recoverable previous target, its verification, and refusal behavior if another publication advances the alias.
4. Scoped dry-run, no-send and synthetic recovery results; real-state paths still untested.
5. Post-change health checks, evidence destinations and failures that trigger rollback.

Keep timestamped live observations separate from synthetic evidence. Restoring a binary or symlink does not prove data recovery or message retraction. Honor retention holds and pending rollout dependencies: synthetic success never authorizes deleting prepared generations, historical checkpoints or rollback material. This checklist authorizes no service switch, provider collection, delivery or deletion.
