# 自习座位增量索引发布数据与决策约定

业务回执含 `find-seat` 的结果、各阶段来源版本及隔离计数。

## 请求与状态

查询由 `POST /api/find-seat` 或 CLI 的 `find-seat` 命令接收。请求示例位于 `sample_data/request.json`。`at` 是观察时刻，接受带时区 ISO 8601。省略时采用服务器 UTC 当前时间。

每个来源版本为不可变快照。`replace` 全量替换，`delta` 依据 `expected` 指定的上一版本应用记录级修改。`operation=remove` 仅用于增量发布。`effective` 指定生效时间，多次操作同一时点时按提交顺序。撤销将旧版本重新激活，旧的发布活动和回执仍可查询。

`starts`（含）和 `ends`（不含）在版本内部限制单条记录的可见区间。无效区间、错误类型和重复 ID 会隔离。未明确允许部分发布时，存在隔离行会终止整个发布。

请求在同一个 SQLite 读快照内选取所有生效版本。各阶段回执记录直接上游的指纹，指纹由渠道、发布流水、来源内容、上游和当次阶段结果计算。

## 来源与业务规则

| 来源 | 字段（必填，问号为可选） | 使用方式 |
|---|---|---|
| `seat_feed` | `branch` text, `title` text, `tags` terms, `sequence` integer | 以分馆和供给流水构建基础座位目录，其他分馆的学习位保持隔离。 |
| `seat_mutations` | `seat` text, `sequence` integer, `event` text, `value` text? | 按座位流水号应用改名、关闭与恢复，检测缺号和重复序号。改名把被替换的名称记入座位曾用名。 |
| `branch_projection` | `branch` text, `tag` text, `in_service` flag, `normalized` text | 按必要设施交集生成当前可被索引的座位集合。 |
| `seat_postings` | `term` text, `weight` decimal | 按当前在线名称构建词项倒排，按匹配词项权重组合；曾用名命中排在当前名命中之后。 |
| `opening_gate` | `target` text, `kind` text, `closed` flag | 对当前检索命中实施分馆开馆和局部座位预约限制。 |
| `generation_switch` | `branch` text, `generation` text, `cap` integer | 按当前分馆的代际配置对外签发可预约座位与匹配词项。 |

## 旧称呼检索

改名不会抹掉旧称呼：座位条目携带 `former`（曾用名到停用流水号的映射），查询先列当前名命中，再列仅靠曾用名命中的座位，同一座位只出现一次，相同查询输入的结果顺序一致。曾用名只在当前可索引集合内匹配——已封闭或不再满足所需设施的座位不能借旧称呼回来，其他分馆的旧称呼也不会混入本分馆结果。

同一旧称呼被多个座位占用时，认定给最晚停用该称呼的座位（停用流水号高者，并列时按座位标识字典序），旧称不会同时指向两个座位。`aliases.recognized` 列出本分馆全部旧称认定，`aliases.contested` 说明争议旧称最终认定给谁、哪些座位落选。座位上的 `matched` 是当前名命中词项，`matched_former` 是旧称呼命中词项。

## 输出

`status=served` 表示已完成裁决。业务空集仍返回一份回执。`result.items` 为按业务顺序选出的对象，`result.reasons` 逐项说明排除或降级。缺失生效版本时返回 `unavailable`，写入遇到过期的 `expected` 返回 HTTP 409。

样例中混入缺字段、空区间和同 ID 上下游冲突。查询使用干净的有效行，隔离内容可通过来源历史回查。
