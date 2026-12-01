# 本地植物目录检索质检单 · 业务规格

苗圃目录编辑提交植物检索金标查询组。保留俗名歧义和苗木地区多解，比较版本前后的倒排命中、倒数排名和禁售误召回。

最终输出为可打印的目录上线签批单。决策状态以 `result.decision` 为准，`stages` 按计算顺序保留输入与结果摘要。

## 决策阶段

### `query_cards`

保留同名异区查询，规范化检索词并锁定稳定查询标识。

输入字段 `cards`（rows）。

可复算核对项 `canonical_cards.1.term`。

### `taxon_judgment`

按词、苗木地区和商品身份取不晚于冻结日的有效标注；等时版本矛盾报错。

输入字段 `canonical_cards`（rows）、`judgments`（rows）、`frozen_day`（int）。

可复算核对项 `plant_labels.Q2.banned`、`plant_labels.Q3.positive`。

### `catalog_comparison`

使用首个合规正例的倒数排名，同时记录首屏出现的禁售苗。

输入字段 `plant_labels`（obj）、`control`（obj）、`variant`（obj）、`max_rank`（int）。

可复算核对项 `pairwise_checks.0.before.rr`、`pairwise_checks.1.before.restricted`。

### `risk_cohorts`

在苗木地区中独立统计可评分查询与禁售命中，并保留逐条差值。

输入字段 `pairwise_checks`（rows）。

可复算核对项 `region_review.海岸.gain`、`region_review.山麓.scored`。

### `release_dossier`

生成适合打印的签批证据，禁售和弱地区优先于平均排名提升。

输入字段 `region_review`（obj）、`changed_index`（str）、`min_region_gain`（num）、`max_restricted`（int）、`pairwise_checks`（rows）。

可复算核对项 `decision`、`version`、`restricted`。

## 工作台功能

### `retest_desk`

按班次名额给排序退步的查询派复测工单，不进入签批流水线，由工作台单独调用。

首个合规命中跌出首屏（`after.rr` 为 0）的急单优先；其余候选按所属苗区连续未派单班次数降序，查询标识字典序兜底。同名异区查询按（查询, 地区）各自结单，复测结论必须挂在台账中同查询同地区的工单上，跨查询或跨地区互用不予结单。索引更新只有改变了该查询的首屏（`variant` 去重截断后的首页），旧复测结论才失效并允许重新派单。同班重跑时台账中本班已派工单原样复用，名额只核销一次；`shift_log_append` 给出应追加进台账的新派单。结单追溯见 `closed[].closed_by`，记录结单所用的索引版本、首屏指纹、班次与结论。

输入字段 `pairwise_checks`（rows）、`variant`（obj）、`max_rank`（int）、`changed_index`（str）、`shift`（str）、`quota`（int）、`shift_log`（rows）、`retest_archive`（rows）。

可复算核对项 `retest_board.quota.remaining`、`retest_board.orders.0.ticket`。

## 单据与核对

`rows` 是由对象组成的数组，`obj` 是键值对象，`words` 是字符串数组，`ints` 是整数数组。数值须有限。快照中的后续字段由前序模块派生。

单据时点使用业务输入约定的分钟或日序，具体单位见阶段规则。运行指纹以按键排序的 UTF-8 JSON 计算 SHA-256。相同单据与策略重跑生成同一指纹。

下游动作由 `result.handoff` 记录。业务状态与请求错误分别处理。字段缺失或无效返回 422。有效单据依据模块输出给出签发、冻结、转派或保留证据的结论。
