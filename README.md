# 会员空间平台 · 社群朋友圈文案输出 Schema（S5-OPS-021）

运营辅助模块里「社群 / 朋友圈文案」这一项输出的字段约束：`schemas/ops/community_copy.v1.json`
（JSON Schema **draft 2020-12**），已登记到 `schemas/registry.json`，附 10 份虚构样例（5 合法 + 5 非法）、
字段说明表与 142 条单元测试。

三条贯穿全篇的规则写进了 Schema 本身，而不是文档里的一句提醒：

- **建议时点只给人看**：`reminders.suggested_time` 与 `suggested_slots` 只作员工参考，
  任何模块都不得据此自动发送。顶层 `additionalProperties=false`，写 `auto_send` / `send_at`
  之类的字段会被直接判非法（`samples/ops/invalid/auto_send_key.json` 就是这份反例）。
- **校验通过只进复核队列**：`integration/review_queue_stub.py` 只入队（`decision=review_queue`、
  `auto_send=False`），没有发送方法，`send()` 调用即抛 `NotImplementedError`。
- **AI 不计算金额**：Schema 不承载金额字段；正文里出现「200 元」这类文本只进 `lint_issues`
  提示人工核对，不影响校验结论。

全部样例为虚构数据，不含真实个人信息与企业信息，交付物中不出现客户名称。

## 目录

```
schemas/ops/community_copy.v1.json   Schema 本体（draft 2020-12，字段说明内嵌 description）
schemas/registry.json                注册表：未登记的 Schema 网关不加载；含 sha256
tools/community_copy_lib.py          校验库：Schema 校验 + day 唯一性代码检查 + lint 建议 + 运行期哈希校验加载
tools/validate_community_copy.py     校验 CLI（单份 / 样例矩阵）
tools/check_registry.py              注册表一致性 CLI（--update 回填 sha256）
samples/ops/                         10 份虚构样例 + manifest.json
integration/review_queue_stub.py     S5-GW 复核队列接口桩（只入队，不发送）
tests/                               142 条单元测试（结构 / 样例 / 边界 / 注册表 / 队列 / CLI / lint）
docs/field-table.md                  字段说明表（逐字段：类型、必填、约束、违反时的错误码）
evidence/tests.txt                   pytest + 样例矩阵 + 注册表校验的实跑输出
```

## 快速开始

```bash
pip install -r requirements.txt      # 只有 jsonschema；pytest 用系统已有的
python tools/validate_community_copy.py --samples samples/ops   # 末行：与预期一致 10/10
python tools/check_registry.py                                  # 注册表 $id / sha256 一致
python -m pytest                                                # 142 passed
```

单份校验：

```bash
python tools/validate_community_copy.py --file samples/ops/invalid/suggested_time_25_00.json
# ❌ .../suggested_time_25_00.json：1 项违规
#    - reminders[1].suggested_time [pattern] 格式不合法：需为 24 小时制 HH:MM（00:00–23:59，两位补零）
```

## Schema 结构

| 位置 | 约束 |
| --- | --- |
| 顶层 | `additionalProperties=false`，必填 `variants` / `reminders` / `suggested_slots`，可选 `lint_issues` |
| `variants` | 对象，必填 `short`(≤60 字) / `medium`(≤150 字) / `long`(≤300 字)，封闭 |
| `reminders` | 3–4 项；`day` ∈ {T-3, T-1, T-0, T+1} 且互不重复；`suggested_time` 匹配 `HH:MM`；`text` ≤80 字 |
| `suggested_slots` | 1–4 项；`channel` ∈ {社群, 朋友圈}；`day` 同枚举（本方案按相对日收窄，需客户确认）；`time` 匹配 `HH:MM` |
| `lint_issues` | 可选，≤20 项；`code` 枚举 6 种；不参与通过/失败判定 |

每个对象的 `additionalProperties` 都是 `false`（测试 `test_every_object_is_closed` 逐层遍历断言），
每个属性都有 `description`（`test_every_property_has_description`）。

### `day` 唯一性：为什么用两层

验收要求「`day` 重复必须失败，用 `uniqueItems` 或自定义检查」。`uniqueItems` 只能抓完全相同的两条，
抓不到「`day` 相同、文案不同」。所以 Schema 里两条都写：

1. `uniqueItems: true` —— 完全重复的条目；
2. 四个 `not { contains {day==X}, minContains: 2 }` —— 同一 `day` 至多一条（能抓文案不同的重复）。

代码层再独立实现一遍（`duplicate_reminder_days()`），给出 `reminders[2].day` 的下标级定位。
`samples/ops/invalid/reminders_day_duplicate.json` 只改 `day` 不改文本，正好证明第 2 层在起作用。

## 10 份虚构样例

| 样例 | 预期 | 说明 |
| --- | --- | --- |
| valid/event_recap_medium.json | 通过 | 活动回顾；40 / 73 / 202 字，3 条提醒 T-3/T-1/T-0，2 个时段 |
| valid/resource_match_digest.json | 通过 | 对接周报；4 条提醒覆盖四个 day，4 个时段达上限 |
| valid/new_member_welcome.json | 通过 | 新会员欢迎；带 `lint_issues: []`，1 个时段（下限） |
| valid/site_visit_notice.json | 通过 | 走访通知；提醒跳过 T-0（T-3/T-1/T+1），证明 day 不必连续 |
| valid/monthly_ops_brief.json | 通过 | 月度简报；4 条提醒 + 3 个时段，含 T+1 复盘 |
| invalid/missing_long.json | 失败 | **验收 1**：缺 `long` 档 → `required` |
| invalid/reminders_day_duplicate.json | 失败 | **验收 2**：两条都是 T-1、文案不同 → `reminder_day_duplicate` |
| invalid/suggested_time_25_00.json | 失败 | **验收 3**：`reminders[1].suggested_time=25:00` → `pattern` |
| invalid/short_too_long.json | 失败 | `short` 恰 61 字（边界 +1）→ `maxLength` |
| invalid/auto_send_key.json | 失败 | 顶层写 `auto_send: true` → `additionalProperties` |

复跑：`python tools/validate_community_copy.py --samples samples/ops`，末行 `与预期一致 10/10`。

## 验收对照

| 验收原文 | 交付物 | 用例 | 断言 |
| --- | --- | --- | --- |
| 1. 缺少 long 档位的样例校验失败（单元测试） | `samples/ops/invalid/missing_long.json` | `tests/test_samples.py::test_ac1_missing_long_sample_fails`、`test_ac1_test_missing_long_is_rejected_pure_schema`、`test_ac1_each_tier_is_required` | 违规码 `required`、定位 `variants.long`；短/中档缺失同样失败 |
| 2. reminders 中 day 重复的样例校验失败（uniqueItems 或自定义检查） | `samples/ops/invalid/reminders_day_duplicate.json` | `test_ac2_duplicate_day_sample_fails`、`test_ac2_duplicate_day_is_caught_by_schema_alone`、`test_ac2_duplicate_day_is_caught_by_code_check`、`test_ac2_identical_items_hit_unique_items` | 违规码 `reminder_day_duplicate`、定位 `reminders[2].day`；纯 Schema 层与代码层各自拦下 |
| 3. suggested_time 为 25:00 的样例校验失败（单元测试） | `samples/ops/invalid/suggested_time_25_00.json` | `test_ac3_suggested_time_2500_sample_fails`、`test_ac3_out_of_range_times_rejected`、`test_ac3_boundary_times_accepted` | 违规码 `pattern`，定位 `reminders[1].suggested_time`；25:00/24:00/9:30/12:60 全拒，00:00/23:59 通过 |
| 4. 5 份合法样例全部通过、5 份非法样例全部失败（测试输出） | `samples/ops/valid/*`、`samples/ops/invalid/*`、`evidence/tests.txt` | `test_ac4_exactly_five_valid_and_five_invalid_on_disk`、`test_ac4_five_valid_samples_all_pass`、`test_ac4_five_invalid_samples_all_fail`、`test_ac4_invalid_samples_fail_for_the_documented_reason`、`test_ac4_matrix_all_consistent`、`tests/test_cli.py::test_samples_cli_all_consistent` | 磁盘上正好 5+5；逐份与 manifest 期望一致；CLI 末行 `与预期一致 10/10` |

## 对接点（S5-GW：模型网关与 AI 复核队列）

真实网关未就绪，按本单约定先用接口桩。替换时只改 `integration/review_queue_stub.py::_post`：

```python
POST {S5_GW_REVIEW_QUEUE_URL}/community-copy:submit
body    = {entry_id, decision: "review_queue", auto_send: false, source, created_at, payload}
鉴权     = S5_GW_TOKEN（只从环境变量读取，不落盘）
前置条件 = 先跑 tools/community_copy_lib.validate(payload)；不通过抛 CommunityCopyError，不产生条目
```

- 网关侧加载 Schema 前先查 `schemas/registry.json`：未登记、或 `sha256` 与文件不一致的 Schema 直接拒绝加载
  （`tools/check_registry.py` 与运行期 `load_schema_verified()`，测试 `test_registry_check_detects_sha_drift`、
  `test_verified_load_detects_edited_schema` 覆盖）。
- 幂等：同一份 payload 按规范化（键排序、压缩空白）后的 sha256 去重，重试或重复提交只落一条待复核记录
  （`test_resubmit_same_payload_is_idempotent`）。
- 失败不丢稿：投递网关失败（未实现 / 超时 / IO 错误）时条目降级为 `pending_gateway` 并记录 `last_error`，
  仍留在队列里，`retry_pending()` 可重投（`test_gateway_failure_degrades_without_losing_the_draft`）。
- 队列条目固定 `auto_send=False`；`suggested_time` / `suggested_slots` 不参与任何定时或发送判断。

## 数据与配置来源

| 数据/配置 | 来源 | 获取方式 |
| --- | --- | --- |
| 文案三档字数上限（60 / 150 / 300） | 本单范围说明（S5-OPS-021） | 固化在 Schema `maxLength`，测试 `test_variants_length_caps` 断言等于这三个值 |
| `day` 与 `channel` 取值集合 | 本单范围说明 | 固化在 Schema `enum`，测试 `test_reminders_bounds_and_item_rules` / `test_suggested_slots_bounds_and_item_rules` 断言枚举值 |
| 10 份样例 | 本仓库 `samples/ops/`（全部虚构，人工编写） | `manifest.json` 逐份声明 expect 与原因；测试 `test_manifest_lists_every_sample_once` 保证清单与磁盘一致 |
| Schema 注册信息 | `schemas/registry.json` | `tools/check_registry.py` 比对 `$id` 与文件 sha256；改 Schema 后需 `--update` 回填 |
| 复核队列地址与令牌 | 环境变量 `S5_GW_REVIEW_QUEUE_URL` / `S5_GW_TOKEN` | 只从环境变量读取，仓库内无任何密钥 |

## 测试

`python -m pytest` → `142 passed`（`evidence/tests.txt` 末行）。

覆盖：Schema 结构自检（封闭性、上限、枚举、`day` 唯一性编码、说明齐全、无发送字段）、
10 份样例矩阵、边界（60/61、150/151、300/301、80/81、3–4 条、1–4 个时段）、
封闭性反例（顶层/嵌套 6 种额外字段）、注册表（sha 漂移、缺文件、重复登记、`auto_send=true`、
运行期加载拒绝改过的 Schema）、复核队列（入队、拒收、幂等去重、投递失败降级、无发送方法）、
CLI（退出码与 `与预期一致 10/10`）、lint（金额类文本不改结论）。

## CI

`.github/workflows/schema-ci.yml`：push / pull_request / workflow_dispatch 触发，依次跑
样例矩阵 → 注册表一致性 → `python -m pytest`（Ubuntu + Python 3.11）。

| 运行 | 内容 | 结论 | 链接 |
| --- | --- | --- | --- |
| 47552167000 | 当前代码，142 passed | success | [runs/47552167000](https://github.com/laisy25/clawhunt-2444-community-copy-schema/actions/runs/47552167000) |
| 47551878591 | 首次提交，133 passed | success | [runs/47551878591](https://github.com/laisy25/clawhunt-2444-community-copy-schema/actions/runs/47551878591) |

运行日志摘要见 `evidence/ci-run.txt`（含 `与预期一致 10/10`、`注册表校验通过`、`142 passed`）。
补 README 链接的那次提交只改文档，同样跑绿，可在仓库 Actions 列表看到。

## 不含项与修改边界

- 不含文案生成模型本身与提示词调优：本单只交付字段约束、样例与校验。
- 不含金额计算与金额字段：AI 不计算金额，Schema 不承载金额；正文里的金额样文本只进 lint 提示、交人工核对。
- 不含真实网关实现与发送通道：S5-GW 与小程序端的工单负责；这里只有接口桩。
- 不含 lint_issues 命中后的业务处置规则（只提示、不判定，处置归运营）。
- 不含 Figma 等设计稿；不引入任何向境外发送数据的第三方 SDK。
- 修改边界：验收标准 4 条不变的前提下，`enum` 取值集合与字数上限的调整按「改 Schema → 跑测试 →
  `tools/check_registry.py --update`」走；若客户要求改 `day` 的语义（相对日改成绝对日期），
  属于范围变更，需另开工单确认后再改。
