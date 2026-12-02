# 为实际验证的版本保留证据

[English](validation-evidence.md)

本地验证承担质量门禁时，使用 `scripts/validation-receipt.py` 执行明确的检查计划，并记录执行前后的源码版本、依赖锁哈希和实际结果。仅需 Python 3.11+ 与 Git。工具不安装依赖、启用 CI、修改 hook 或部署。

## 执行检查计划

先解析工作区根目录。计划与结果放在仓库之外、归消费者所有的新任务目录。输出不能位于 Git 能识别的任何工作树、Git 元数据目录或裸仓库内，包括没有声明为 source 的仓库。下面 JSON 的路径是占位符，不会展开 shell 变量。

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

计划属于可信的可执行输入，运行前审查每条命令。工具不隐式调用 shell，不解释管道、变量展开或赋值。Windows 的 `.cmd`/`.bat` 入口可能被系统隐式交给 shell，因此会被拒绝，请直接选择解释器可执行文件。显式声明的 shell 也属于计划中的可执行内容，须审查。先准备锁定环境并明确选择解释器；按所有者的任务缓存生命周期将缓存放在源码之外。列出测试实际使用的所有 provider 检出，再由集成检查核验安装包和二进制身份：仅列出源码不能证明安装的运行时来自该版本。

每个 source 必须明确提供 `locks`，其中是所属检出内不重复的相对路径；确实没有依赖锁才用 `[]`。每项检查必须明确声明布尔值 `required`，且至少有一项必需检查。用 `skip_reason` 记录不可执行或本次不覆盖的检查。跳过必需检查会阻止通过；可选检查的失败和跳过仍然可见。未知字段会被拒绝。

命令失败后继续收集结果。`timeout_seconds` 默认 1800，接受大于零且不超过 86400 的值。超时后 Python 终止直接子进程；命令须自行回收其子进程，本工具不监管脱离父进程的服务。中断会保留部分证据，未完成必需检查阻止通过。崩溃或断电可能留下未完成的 candidate 回执，不能把缺少失败记录视为成功。

## 阅读回执

新目录包含 `receipt.json` 和每项检查独立的 stdout/stderr 日志。证据包括计划、完整 Git 提交号、含未跟踪文件和 submodule 变化的状态（覆盖 submodule 忽略配置）、依赖锁 SHA-256、工具和原计划哈希、Python/平台信息、完整参数与工作目录、时间和退出码。不导出环境变量，但路径、参数和日志仍可能私密；不要把秘密写进参数或公开未经审查的证据。Unix 目录权限为 `0700`，新文件为 `0600`；Windows 使用所有者的私有数据 ACL 规则。

| 结果 | 含义 |
| --- | --- |
| 退出 `0`、`validated` | 必需命令均返回零；声明源码起止状态干净，源码与依赖锁身份未变。 |
| 退出 `1`、`candidate` | 必需检查未完成或未通过，或源码身份有变化/不干净。查看 blockers 和日志。 |
| 退出 `2` | 输入无效、初始证据不可用或存储出错，不能认定验证成功。 |

源码快照还通过 `git ls-files -v` 递归检查已初始化且配置为活跃的 submodule。任何 `assume-unchanged` 或 `skip-worktree` 条目都会阻止通过，即使当时文件恰好与提交一致。省略已跟踪内容的 sparse checkout，以及未初始化或配置为非活跃的 submodule，无法提供完整源码证据。回执保留相关条目和不可用的 submodule 状态；Git 只读操作禁用可选索引写入。工具不清除标记、初始化 submodule 或修改源码配置。请用独立完整检出验证，或由所有者按常规流程处理标记后再建立新 attempt。

通过仅覆盖声明计划。退出零不证明测试没有跳过，仍须保留仓库要求的报告、禁止跳过的门禁和覆盖率阈值。起止比较无法发现中途修改后又恢复的情况。除非明确检查，工具不证明安装环境、编译器、数据、性能、远端 CI 或分支保护。可选失败不阻止本计划通过，但不能声称全部检查通过。

证据旁保留无秘密的 `REPRODUCE.md`：工具与源码不可变版本、依赖锁、环境创建命令、数据/夹具身份、重跑命令、未覆盖项与环境退役条件。源码快照和环境不放入可丢弃缓存。已有输出不会复用或覆盖，失败后建立新 attempt。写入失败或磁盘满意味着完成状态无效，即使命令已结束。

## 跨仓库版本组合

将 `sources_before` 看作本次观察的一组版本，记录验收实际使用的 consumer、provider、SDK/core、二进制和数据契约身份。有证据的旧版本固定可以是合理选择。各自通过的 PR 不能证明组合兼容。

- **候选：** 已选定版本，要求的验收尚未完成。
- **已验证组合：** 已对该组合执行验收，说明夹具、数据范围和不支持的路径。
- **已部署组合：** 另行观察安装版本、加载的服务命令、别名与切换后健康状态，保留部署证据和实际旧回滚目标。

工具仅产生 candidate 或 validated，没有提升为 deployed 的选项。使用现有[生产版本清单](tools.en.md#production-version-inventory)只读发现运行状态，并保留其局限。源码合并和演练均不等于部署。

## 真实变更前的恢复证据

为关键的数据、研究/运行时和发布链路执行 owner 提供的恢复测试，使用合成输入及独立任务输出，设置 `evidence_kind` 为 `synthetic-rehearsal`。按适用范围覆盖中断、重试/幂等、损坏、发布锁、部分发布和回滚。断言须检查失败证据和原有有效输出被保留，不能仅看命令成功。

另行授权真实操作之前，记录：

1. 实际活跃的 provider/consumer 版本与二进制，以及引用它们的加载 unit。
2. 操作可能改变的状态库、锁、别名、输出，以及其他写入者和下游消费者。
3. 实际可恢复的旧目标、核验办法，以及其他发布推进别名后的拒绝行为。
4. 明确范围的 dry-run、无发送和合成恢复结果，尚未验证的真实状态路径。
5. 切换后健康检查、证据位置和触发回滚的失败条件。

真实观察单独记录时间，不与合成证据混用。恢复二进制或软链接不证明数据恢复或消息撤回。遵守保留暂停与待发布依赖：合成成功不授权删除预备 generation、历史 checkpoint 或回滚材料。本清单不授权服务切换、供应商采集、消息投递或删除。
