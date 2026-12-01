# Find the owner before changing a boundary

[简体中文](architecture-navigation.zh-CN.md)

Keep detailed responsibility contracts in the repository that owns the domain. A workspace guide should route readers to those contracts, rather than maintain another competing copy. For the quant ecosystem, use the data owner's [repository boundary map](https://github.com/runchengxie/quant-market-data-platform/blob/main/docs/architecture/quant-repo-boundaries.en.md) as the cross-repository entry point, then follow the owner's current contract and migration limits.

| Role | Owner entry point | Boundary to preserve |
| --- | --- | --- |
| Data | [quant-market-data-platform](https://github.com/runchengxie/quant-market-data-platform) | Provider access, governed assets, point-in-time semantics, quality and data publication. |
| Engine | [quant-backtest-engine](https://github.com/runchengxie/quant-backtest-engine) | Reusable financial execution and account ownership; explicit supported engine capabilities. |
| Platform | [quant-platform](https://github.com/runchengxie/quant-platform) | Strategy-independent selection, optimization, risk, research mechanisms and shared contracts. |
| Runtime | [quant-backtest-runtime](https://github.com/runchengxie/quant-backtest-runtime) | Durable task admission, supervision, state and result publication; no duplicate financial ledger. |
| Research | The configured private research owner | Strategy identity, proprietary hypotheses, features, experiments and promotion evidence. |
| Intel Platform | [quant-intel-platform](https://github.com/runchengxie/quant-intel-platform) | Report generation and versioned public artifacts; no private deployment dependency. |
| Pages | [quant-intel-pages](https://github.com/runchengxie/quant-intel-pages) | Presentation and frontend build/deployment; consume approved publication artifacts. |
| Deploy | The configured private deployment owner | Installed release pins, private operational configuration, schedulers, health and rollback. |

This is a navigation index, not a declaration that every candidate capability is production ready. The domain owner's versioned contracts decide exact APIs, supported capabilities and migration status. Do not publish private research/deployment internals in a public workspace index.

Change the owning contract first and update consumers through supported APIs, installed CLIs or versioned assets. Keep compatibility adapters thin, name their owner and retirement condition, and preserve historical reproduction pins. A dependency on an upstream private helper or source checkout is a boundary issue even when the current combination passes its tests.

For each change, retain an external [version-combination receipt](validation-evidence.md#cross-repository-combinations), including installed dependency and binary identity checks when applicable. Generate current source/runtime inventories from observations rather than hand-maintaining an assumed deployed version list. Link current architecture pages to the authoritative map; label historical maps with their revision and superseding page instead of silently changing historical records.
