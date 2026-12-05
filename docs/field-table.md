# 字段说明表 · `schemas/ops/community_copy.v1.json`

配套 Schema：`schemas/ops/community_copy.v1.json`（JSON Schema **draft 2020-12**，`$id` = `https://schemas.member-space.invalid/ops/community_copy.v1.json`）。
字数单位是 **Unicode 码点**：一个汉字、一个字母、一个数字都算 1 字（Python `len()` 口径）。

## 一、顶层

| 字段 | 类型 | 必填 | 约束 | 说明 | 违反时 |
| --- | --- | --- | --- | --- | --- |
| `variants` | object | 是 | `additionalProperties=false`，必填 `short`/`medium`/`long` | 同一文案的三个长度档位；三档都必填，互不裁剪 | 缺档 → `required`；多写档位 → `additionalProperties` |
| `reminders` | array | 是 | 3–4 项，`uniqueItems=true`，每个 `day` 至多一次 | 发布前提醒清单，按相对活动日的时点组织 | 条数越界 → `minItems`/`maxItems`；同 day 重复 → `reminder_day_duplicate` |
| `suggested_slots` | array | 是 | 1–4 项 | 建议发布时段（渠道 + 相对日 + 时刻）。**仅供员工参考，任何模块都不得据此自动发送** | 条数越界 → `minItems`/`maxItems`；渠道未知 → `enum` |
| `lint_issues` | array | 否 | 最多 20 项 | 静态检查提示；不改变校验结论，也不会被发送 | 结构不符 → `additionalProperties`/`required`/`enum` |

顶层封闭：写入 `auto_send`、`send_at`、`scheduled_at` 之类的字段一律判为非法——**这份 Schema 里不存在发送开关**。

**AI 不计算金额**：Schema 不承载任何金额 / 价格字段，校验器也不做金额运算；正文里出现「200 元」这类文本，
只由 lint 产出一条 `amount_like` 提示交人工核对（`docs/field-table.md` 与 README「不含项」都写明）。
**校验通过只进复核队列**：`decision=review_queue`、`auto_send=false`，队列桩没有发送方法。

## 二、`variants`（三个长度档位）

| 字段 | 类型 | 必填 | 上限 | 用途 | 违反时 |
| --- | --- | --- | --- | --- | --- |
| `variants.short` | string | 是 | ≤60 字，≥1 字 | 社群接龙、朋友圈评论等窄位 | 超长 → `maxLength`；空串 → `minLength` |
| `variants.medium` | string | 是 | ≤150 字，≥1 字 | 朋友圈正文、社群群发 | 同上 |
| `variants.long` | string | 是 | ≤300 字，≥1 字 | 公众号转载、活动长图文案 | 同上 |

三档都禁止控制字符（`^[^\x00-\x1f\x7f]+$`）。档位之间不做自动截断：写长了就判失败，由员工自己压。三档字数应递增（short ≤ medium ≤ long），这条**只作为 lint 建议**提示，不做硬失败——因为「长档换个写法」是运营的常见做法。

## 三、`reminders`（3–4 项）

| 字段 | 类型 | 必填 | 约束 | 说明 | 违反时 |
| --- | --- | --- | --- | --- | --- |
| `reminders[].day` | string | 是 | 枚举 `T-3` / `T-1` / `T-0` / `T+1`，且全数组内**互不重复** | 相对活动日：提前三天、提前一天、当天、次日 | 取值越界 → `enum`；同 day 出现两次 → `reminder_day_duplicate` |
| `reminders[].suggested_time` | string | 是 | `^([01][0-9]\|2[0-3]):[0-5][0-9]$` | 建议时点，24 小时制 HH:MM。**仅供员工参考，任何模块都不得据此自动发送**；不参与定时任务、不写发送队列 | `25:00`、`24:00`、`9:30`、`12:60` → `pattern` |
| `reminders[].text` | string | 是 | ≤80 字，≥1 字，无控制字符 | 这一步该做什么 | 超长 → `maxLength` |

`day` 不必连续（例如只写 T-3 / T-1 / T+1，跳过 T-0 是合法的），只要求不重复。

### `day` 唯一性是怎么表达的（对应验收 2）

标准 JSON Schema 没有「按某个属性去重」的关键字，所以这里叠了两层：

1. `uniqueItems: true` —— 抓**完全一样**的两条（连 text 都相同）；
2. 对四个 day 各写一条 `not { contains {day == 该值}, minContains: 2 }` ——
   意思是「匹配该 day 的条目**少于 2 个**」，即同一 day 至多一条。这层能抓「day 相同、text 不同」，
   也就是验收 2 那份样例的情况（`uniqueItems` 对它无效）。

代码层 `tools/community_copy_lib.py::duplicate_reminder_days()` 再用一遍独立实现，
输出 `reminders[2].day` 这种下标级定位，方便员工改稿。两层结论一致，测试里分别断言。

## 四、`suggested_slots`（1–4 项）

| 字段 | 类型 | 必填 | 约束 | 说明 | 违反时 |
| --- | --- | --- | --- | --- | --- |
| `suggested_slots[].channel` | string | 是 | 枚举 `社群` / `朋友圈` | 发布渠道 | 其他值 → `enum` |
| `suggested_slots[].day` | string | 是 | 枚举 `T-3` / `T-1` / `T-0` / `T+1` | 相对活动日。**假设（待客户确认）**：本单范围里只写了「day」，没有给取值集合，此处按与 `reminders.day` 同一枚举收窄；若客户原意是绝对日期或星期，改这一处 enum 即可 | 越界 → `enum` |
| `suggested_slots[].time` | string | 是 | HH:MM，同 `suggested_time` 的正则 | **仅供员工参考，任何模块都不得据此自动发送**；不写发送队列、不建定时任务 | 越界 → `pattern` |

`day` 采用的是和 `reminders` 相同的相对日枚举——本单范围里没有给出别的取值集合，
用同一套枚举可以让「提醒」和「发布时段」对得上。这是**本方案的收窄解释，需客户确认**：
若原意是绝对日期或星期几，只改这一处 enum 与字段说明，测试断言跟着改。

## 五、`lint_issues`（可选）

| 字段 | 类型 | 必填 | 约束 |
| --- | --- | --- | --- |
| `lint_issues[].code` | string | 是 | 枚举：`too_long` / `too_short` / `tier_order` / `amount_like` / `forbidden_word` / `tone` |
| `lint_issues[].field` | string | 否 | ≤64 字符，如 `variants.short` |
| `lint_issues[].message` | string | 是 | ≤200 字 |

`lint_issues` 是模型自检或校验器提示的落点；它**不参与**通过/失败判定（`validate()` 不看它），
也不会被复核队列当作发送内容。`amount_like` 用于把「出现金额样文本」提给人工——金额不由 AI 计算。

## 六、策略字段（Schema 注解）

| 注解 | 值 | 含义 |
| --- | --- | --- |
| `x-send-policy.auto_send` | `false` | 本 Schema 不承载自动发送 |
| `x-send-policy.landing` | `review_queue` | 校验通过只进 AI 复核队列 |
| `x-amount-policy` | 文本 | AI 不计算金额 |
| `x-length-unit` | 文本 | 字数按 Unicode 码点计 |
