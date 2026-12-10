# 预约转化登记 · 测光咨询联络卡印次

本店印刷测光咨询联络卡：四个登记层（卡口 `K` / `M42` × 联系方式 `phone` 电话 / `web` 网址）
各有 **20 张十人单**（每张 10 个咨询，共 80 张原单、800 个咨询）。两处发卡点
（老客回访、展会）各 100 张，共用一个印版，卡面只能印电话或网址中的一种。

实现位于 [`domain/print_cards.py`](../domain/print_cards.py)，表结构见
[`domain/migrations/060_print_cards.sql`](../domain/migrations/060_print_cards.sql)，
规范种子数据见 [`fixtures/print_cards.json`](../fixtures/print_cards.json)，
验收测试见 [`tests/test_print_cards.py`](../tests/test_print_cards.py)。

## 故事数据与本印次结论

K 口电话层的 200 个咨询：整批登记曾粗估「每百人 10 个」（约 20 个预约），
逐张核对 20 张十人单，预约实绩合计为 **16**（每百人 8）。新登记一律以原单
`咨询数/预约数` 逐张求和为准；同一批咨询拆成多少张单，汇总结果相同，
每百人估数与实绩相差不超过 1 人。

规范种子的四层实绩（每层 200 咨询）：

| 卡口 | 渠道 | 原单预约数 | 每百人 | 说明 |
|---|---|---:|---:|---|
| K | phone 电话 | 16 | 8 | 故事锚点：整批粗估 10，原单实绩 16 |
| K | web 网址 | 26 | 13 | K 口客人上网约成的多 |
| M42 | phone 电话 | 30 | 15 | M42 口客人打电话约成的多 |
| M42 | web 网址 | 14 | 7 | M42 网页登记实绩 |

按两处卡口构成（老客：M42 80 / K 20；展会：M42 20 / K 80）与各层转化率做
精确加权（不用先把每层率四舍五入），得到：

| 场地 | 印电话：期望 / 取整 | 印网址：期望 / 取整 |
|---|---:|---:|
| 老客回访（100 张） | **13.6 → 14** | 8.2 → 8 |
| 展会（100 张） | 9.4 → 9 | **11.8 → 12** |
| 两处合计 | **23.0（整数 23）** | 20.0（整数 20） |

两处共用一个印版，按两处合计期望预约人数最大化，**本印次采用 `phone`（电话）**，
合计约成 23 人（老客约 14、展会约 9）；网址方案合计约 20 人。每个场地估计的
`lines` 都带对应层 20 张原单的 `sheets/consultations/appointments`，
店员可直接对着原单核对。

## 工作台命令

所有命令同时登记了场景别名（如 `estimate-print`、`preprint-estimate`、
`issue-print-run`、`inspect-print-run`、`record-sheet`、`record-correction`、
`reconcile-print-registry` 等），见 `python3 -m app commands --role operator`。

| 命令 | 角色 | 输入 | 结果要点 |
|---|---|---|---|
| `preprint-estimate` | 全部 | `{}`，可选 `as_of`、`batch_ref`、`venues` | 四层汇总、两渠道两处估数、`selected_channel` 决策 |
| `register-sheet`（`record-sheet`） | operator+ | `ref?`, `mount`, `channel`, `consultations`, `appointments`, `size?`, `batch_ref?` | 登记一张十人单；重复 `ref` 返回 `duplicate` |
| `record-correction` | operator+ | `ref`, `mount`, `channel`, `reason`, `consultations_delta?`, `appointments_delta?`, `at?` | 晚到更正；只影响之后的估数/印次 |
| `reconcile-print-registry` | 全部 | `{}` | 原单求和 vs 整批每百人粗估，逐批给出 `difference_per_hundred` 与 `within_tolerance` |
| `issue-print-run`（`print-run`） | operator+ | `ref`（默认 `print-run-1`）, `plate?`, `as_of?` | 出单并冻结快照；同 `ref` 重试只回查、不重复出单 |
| `inspect-print-run` | 全部 | `ref` | 回查当时印的联系方式与两处各自估数（冻结快照） |
| `list-print-runs` | 全部 | `after?`, `limit?` | 印次列表 |

卡口/渠道/场地字段接受中英文与常见别名：`K`/`K口`、`M42`/`M42口`、
`phone`/`电话`、`web`/`网址`/`网页`、`old_customers`/`老客回访`、
`exhibition`/`展会`。时间字段接受带时区的 ISO-8601 或 Unix 秒。

## 持久化与时间语义

* `pc_sheets`：十人原单（`UNIQUE(mount, channel, sheet_no)`），是汇总的唯一
  事实来源；聚合只做两次带索引的 `GROUP BY` 求和，拆单方式不影响结果。
* `pc_batch_estimates`：整批登记的每百人粗估，仅用于对账展示。
* `pc_corrections`：付印后晚到的更正记录，带 `arrived_at`；`preprint-estimate`
  可用 `as_of` 限定可见更正。
* `pc_print_runs.snapshot_json`：出单时把四层实绩、两渠道两处估数、所选联系方式
  整体冻结；之后任何更正都不会改写已出印次，下一印次（新 `ref`）的 `issue`
  才会纳入更正。
* 分发层的 `Idempotency-Key`（CLI `--request-key`、HTTP 头）与印次业务键
  `ref` 构成两层幂等：同一原印次重试不产生第二条 `pc_print_runs`。

## 性能

印前估数是只读的单次分组聚合（80 张原单 + 更正表），热路径在常驻连接上约
0.1 毫秒级；验收测试 `test_preprint_estimate_100_queries_at_least_95_under_2ms`
连续查询 100 次并要求至少 95 次 ≤ 2 毫秒。

## 手工核验

```sh
python3 -m app seed
python3 -m app call preprint-estimate --body '{}' --role viewer
python3 -m app call inspect-print-run --body '{"ref":"print-run-1"}' --role viewer
python3 -m app call reconcile-print-registry --body '{}' --role operator
python3 -m unittest tests.test_print_cards -v
pytest -q
```
