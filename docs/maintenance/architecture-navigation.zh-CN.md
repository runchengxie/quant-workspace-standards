# 修改边界前先找到负责的仓库

[English](architecture-navigation.md)

详细职责契约由领域 owner 仓库维护，工作区文档负责导航，避免维护另一套相互冲突的说明。quant 项目体系以数据 owner 的[仓库边界图](https://github.com/runchengxie/quant-market-data-platform/blob/main/docs/architecture/quant-repo-boundaries.md)作为跨仓库入口，再查看各 owner 的当前契约与迁移限制。

| 角色 | Owner 入口 | 应保留的边界 |
| --- | --- | --- |
| Data | [quant-market-data-platform](https://github.com/runchengxie/quant-market-data-platform) | 数据源接入、治理资产、时点语义、质量和数据发布。 |
| Engine | [quant-backtest-engine](https://github.com/runchengxie/quant-backtest-engine) | 可复用金融执行与账户所有权，明确支持的引擎能力。 |
| Platform | [quant-platform](https://github.com/runchengxie/quant-platform) | 与策略无关的选择、优化、风险、研究机制与公共契约。 |
| Runtime | [quant-backtest-runtime](https://github.com/runchengxie/quant-backtest-runtime) | 持久任务准入、监管、状态与结果发布，不重复实现金融账本。 |
| Research | 配置中指定的私有研究 owner | 策略身份、专有假设、特征、实验和晋升证据。 |
| Intel Platform | [quant-intel-platform](https://github.com/runchengxie/quant-intel-platform) | 报告生成与带版本公开产物，不反向依赖私有部署层。 |
| Pages | [quant-intel-pages](https://github.com/runchengxie/quant-intel-pages) | 展示、前端构建与部署，消费经过批准的发布产物。 |
| Deploy | 配置中指定的私有部署 owner | 安装版本固定、私有运行配置、调度、健康检查和回滚。 |

这是导航索引，不意味着所有候选能力已可用于生产。具体 API、能力支持和迁移状态以领域 owner 的版本化契约为准。公开工作区索引不披露私有研究或部署内部细节。

先修改所属领域的契约，再让消费者通过支持的 API、已安装 CLI 或带版本资产接入。兼容适配器保持轻量，注明 owner 和退役条件，保留历史复现版本。依赖上游私有 helper 或源码检出，即使当前组合测试通过，也属于边界问题。

每次修改保留外部[版本组合回执](validation-evidence.zh-CN.md#跨仓库版本组合)，适用时核验安装包与二进制身份。当前源码/运行版本清单从实际观察生成，不手工维护猜测的部署版本表。当前架构页链接到权威边界图；历史图注明版本与替代页面，不静默改写历史记录。
