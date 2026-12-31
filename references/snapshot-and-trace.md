# 状态快照、改动记录、自动验证与留痕规范

> 结构示例与可套用的“文件登记表 + 逐文件 Bug/修复时间线”见 [状态快照模板](state-snapshot-template.md)。

## 〇、适用范围（何时必须写状态快照）

> 为什么留痕：一是防止自己记忆被压缩或换人接手时忘事，靠快照一眼查清现状；二是方便用户、同事、客户或其他智能体快速看懂项目；三是授权、同意、批准、模式切换等都有原话依据，防止说话不算数；四是规范化让定位与修改更快、少浪费时间，也能在用户忘记时依据记录提醒并赢得信任。留痕要真实有用，不搞形式主义；记录本身几乎不占空间——35 万字纯文本才约等于 1 MB，相比返工与沟通成本可以忽略。

- **只要需要在文件夹里创作，就必须写状态快照**（工作区 + `state.md`/`state.json` + `changelog.jsonl`）：新项目如此，**接管/继续已有工作文件夹同样如此**——先查看当前内容，再 `init --adopt` 接入工作区（不改已有文件夹名、沿用当前文件夹语言），把已有进展与产物写入快照，之后每轮文件改动用 `change`、计划/清单用 `snapshot`，不能只靠对话记忆。
- **唯一例外**：用户直接给了一个文件、且没有要求整理文件夹里的内容，改动也不大时，可以只处理该文件、不建立工作区快照（同时遵守“只查看该文件，不查看文件夹其他文件”）。
- **例外中的例外**：如果该文件**内容特别大**，或者**修改的内容很多、需要多轮迭代**，也要写状态快照，防止记错修改和内容——在该文件所在文件夹用 `init --adopt` 建立工作区（只读写该文件，不打开其他文件；`--lang` 按当前文件夹已有语言），每轮修改用 `change --file <该文件> --summary "改了什么"` 记录，计划与结论用 `snapshot` 留痕，交付前 `verify`/`audit`。

## 一、文件角色

所有管理数据位于项目根下的**系统管理文件夹**：中文参考模板为 `系统管理/`、英文参考模板为 `system/`，其他语言由参考模板生成的自定义语言包之 `system_dir` 决定（可执行 `python workspace.py init --help` 或查看 `assets/locales/zh.json`、`en.json` 两个参考模板）。文件夹名随首次用户语言固定并锁定；内部文件名是固定的跨语言机器文件名：

| 文件 | 角色 | 谁来写 |
| --- | --- | --- |
| `project.json` | 项目身份、语言（`lang`/`lang_label`/`lang_locked`/`system_dir`/`sample_dir`/`ui`）、类型与规划来源（`kind`/`kind_label`/`kind_rules`/`folder_plan`）、目标、质量模式、自主程度、授权依据、文件夹登记、根文件允许列表、自动验证命令 `checks` | `init` / `domain add` / `domain update` / `mode` / `checks add/remove` / `snapshot --objective` / `allow-root` |
| `state.json` | 机器可读的当前快照：修订号、时间、阶段、摘要、各类清单、产物登记、**改动记录 `changes`**、**最近自动验证 `last_verification`**、工具扫描、进度留痕 | 所有写状态命令经 `refresh()` 统一更新 |
| `state.md` | 由 `state.json + project.json + bugs.json + asset_gate.json + team.json` 与当前文件系统渲染的可读快照，是定位改动的第一入口（含团队智能体与任务快照区块） | `refresh()` 自动渲染，禁止手工改 |
| `bugs.json` | Bug 清单：未修复/已修复、首次出现时间、位置、修复记录与历史、派发对象（`assignee`/`task_id`） | `bug add` / `bug fix` / `bug reopen` / 带 `--bug-fix` 的 `change` / `team bug assign` |
| `asset_gate.json` | 素材样张闸门登记（素材族、轮次、样张、自检、批准、批量、历史） | `init` 创建空闸门；`gate` 命令更新 |
| `team.json` | 团队配置（需求/预算确认）、智能体与专属范围、任务与智能体状态快照、Bug 派发记录 | `team config/agent/task/snapshot/bug` 命令 |
| `rules.md` | 项目规则总表；`AUTO:AUTH`、`AUTO:DOMAINS` 区块自动维护，其余手工持续增补 | 脚本维护自动区块；作者增补其余章节 |
| `tools.md` | 由快照中工具扫描结果渲染的工具清单 | `tool` 命令 |
| `changelog.jsonl` | 只追加的历史记录（每次状态变更一行 JSON） | 所有写状态命令追加；禁止覆盖或删除 |
| `README.md`（根目录） | 工作区入口说明；含 `AUTO:DOMAINS` 区块时随文件夹登记自动更新；已有 README 不覆盖 | `init` 创建；`domain add/update` 更新区块 |

**真相关系**：`state.json`、`project.json`、`bugs.json`、`team.json`、`asset_gate.json` 是数据源；`state.md`、`tools.md` 是确定性渲染（含当前文件定位索引）；`changelog.jsonl` 记录每次变更的时间、摘要、涉及文件与动作；`state.md`/`tools.md` 若与渲染结果不一致，审计报错。

## 二、`state.md`：改动定位的第一入口

`state.md` 按以下顺序组织（标题和表头按项目语言渲染）：

1. **元信息**：项目、修订号、更新时间（项目语言格式）、质量模式、自主程度、当前阶段与状态。
2. **当前摘要 / 创作目标**。
3. **按时间记录的改动**：最近 20 条改动，倒序显示。列为：编号（`CHG-0001`）、时间、改动内容、所在文件夹、涉及文件、自动验证结果、关联 Bug。全部记录保存在 `state.json.changes` 与 `changelog.jsonl`，可用 `locate` 搜索。
4. **未修复的 Bug**：Bug 编号、首次出现时间、严重度、所在文件夹/文件、问题（含详情）。
5. **已修复的 Bug（含出现时间与修复时间）**：Bug 编号、首次出现时间、修复时间、已修复问题与修复内容（附改动编号）、验证结果。呈现形式如：`2026年12月15日 已修复：第二章时间线与第一章冲突 —— 补完第二章并修正时间线（CHG-0004）`，并与首次出现时间 `2026年12月10日 21:15` 同列。
6. **最近一次自动验证**：验证时间、结果、结构审计错误/警告数、项目检查的逐项结果（命令名、通过/失败/超时、退出码）。
7. **文件定位索引**：按已登记文件夹分组，列出每个作品文件的相对路径、最后修改时间、产物登记状态、关联的未修复 Bug ID（按项目语言渲染）。默认最多列出 200 个文件；超出时提示用 `locate` 或直接查看；生成产物文件夹（如 `构建/`、`build/`）与隐藏/缓存目录不列入索引。修改任何文件前先看这里。
8. **清单**：已完成、进行中、待办、阻塞、下一步、关键决策、待确认问题（各自独立小节）。
9. **产物登记、素材样张闸门、团队智能体与任务快照、工具扫描、最近 10 条进度留痕**（按此顺序排列，完整见 changelog）。团队区块含需求/预算确认状态、智能体与专属范围表（不可越权）、任务与最新状态快照表（任务、内容、负责智能体、状态、最新快照时间+摘要+下一步+阻塞）、Bug 派发表；未启用团队时显示“尚未启用团队智能体”。数据源为 `team.json`，由 `team` 命令自动刷新。

### 几分钟内定位到要改的文件

1. 读 `state.md`：看“当前摘要/下一步”、最近的“按时间记录的改动”、未修复 Bug 与“文件定位索引”。
2. 需要更精确时运行：

```text
workspace.py locate <项目根> 关键词1 [关键词2 ...] [--limit 30] [--json]
```

- 多个关键词需**全部命中**（不区分大小写）。`locate` 同时检索：文件路径、产物登记状态、关联 Bug 标题/详情/修复说明、文件夹名称/用途/边界、改动记录（编号、摘要、备注、文件夹、文件、Bug）、Bug（含已修复）、自动验证检查命令、关键决策、团队智能体（编号/名称/角色/范围/备注）与团队任务（编号/标题/负责智能体/状态/范围/最新快照）。
- 输出按“相关文件夹 / 相关文件 / 相关改动 / 相关 Bug / 相关自动验证检查 / 相关关键决策 / 相关团队智能体 / 相关团队任务”分组，文件行附最后修改时间、登记状态、未修复 Bug 与最近改动及其验证结果，帮助你只读必要文件。
3. 只打开命中的文件与相关段落；不要重读整个项目。
4. 改完立即运行 `change`（记录时间/文件夹/文件并自动验证）。如果发现新 Bug 或修复 Bug，按对应命令登记。

## 三、核心数据结构

### 1. `project.json` 关键字段

- `name`、`kind`（内置 `novel`/`game`/`general`，或 `--plan` 时的自定义名称）、`kind_label`、`kind_rules`（`rules.md` 第 3 节专项规则来源）、`folder_plan`（`custom`=按需求 `--plan` 定制，`builtin`=内置参考蓝本）、`lang`、`lang_label`、`lang_locked`（首次用户语言锁定标记，恒为 `true`）、`system_dir`、`sample_dir`（如 `素材/样张`）、`ui`（项目语言界面文案，含 `months`/`date_pattern`）。
- `objective`：创作目标与验收范围；用 `snapshot --objective "..."` 更新。为空时审计警告 `W_OBJECTIVE_MISSING`。
- `quality_mode`：`standard` / `casual`；`autonomy`：`confirm` / `self_direct`；`authorization`：模式依据。只能通过 `mode --evidence "..."` 修改并留痕。
- `domains`：顶级文件夹登记（`path`、`label`、`purpose`、`not_for`）；`optional_domains`：蓝图建议但未创建的可选文件夹；`root_files_allowed`：允许放在根目录的文件名/通配模式及原因。
- `checks`：自动验证命令列表，每项 `{name, command, timeout}`（超时秒数 1–3600，默认 120）。

### 2. `state.json` 关键字段

| 字段 | 含义 | 更新方式 |
| --- | --- | --- |
| `revision` | 修订号，每次状态变更 +1 | 自动 |
| `created_at` / `updated_at` | 创建与最近更新时间（带时区 ISO 8601） | 自动 |
| `phase` / `status` | 当前阶段；`in_progress` / `blocked` / `completed` | `snapshot --phase/--status` |
| `summary` | 一句话现状摘要 | `snapshot --summary` |
| `completed` / `in_progress` / `pending` / `blocked` / `next_steps` / `open_questions` | 当前清单 | `snapshot --done/--doing/--pending/--blocked/--next/--question`（整体替换）或 `--clear` |
| `decisions` | 关键决策，只增不删（去重） | `snapshot --decision` |
| `artifacts` | 当前有效产物登记：`path`、`status`、`updated_at` | `snapshot`/`change` 的 `--artifact 路径#状态`；`snapshot --forget-artifact 路径` 移除 |
| `changes` | 按时间顺序的全部改动记录（见下） | `change` / `bug fix` 自动追加 |
| `next_change_id` | 下一个改动编号计数 | 自动 |
| `last_verification` | 最近一次自动验证对象（见下） | `change` / `bug fix` / `verify` 自动写入 |
| `progress_log` | 进度留痕：`at`、`revision`、`phase`、`note`（`state.md` 显示最近 10 条） | 每次状态变更自动追加 |
| `tool_scan` | 最近工具扫描时间与工具列表 | `tool` 命令 |

### 3. 改动记录 `changes[]`

```json
{
  "id": "CHG-0004",
  "at": "2026-12-15T01:02:00+08:00",
  "revision": 22,
  "summary": "修复 BUG-001：第二章时间线与第一章冲突",
  "folders": ["正文"],
  "files": ["正文/第002章-铜片.md"],
  "bugs_attempted": ["BUG-001"],
  "bugs_fixed": ["BUG-001"],
  "verification": {
    "at": "2026-12-15T01:02:00+08:00",
    "status": "passed",
    "source": "bug_fix",
    "audit": {"ok": true, "errors": [], "warnings": []},
    "checks": [
      {"name": "单元测试", "command": "py -3 -m pytest -q", "status": "passed", "exit_code": 0, "output_excerpt": "..."}
    ]
  },
  "note": "核对时间线"
}
```

- `folders`：改动所在顶层文件夹（来自 `--folder`、`--file` 自动推导或 `--artifact` 推导；`--folder` 必须是已登记文件夹或系统管理文件夹）。`files`：具体改动文件（真实存在）。
- `bugs_attempted`：本次尝试修复的 Bug 编号；`bugs_fixed`：自动验证通过后实际变更为已修复的编号（验证失败时为空列表）。`state.md` 对应列显示“已修复”或“验证未通过”。
- `verification.status` 只有 `passed` / `failed`；失败的改动也会追加记录（诚实留痕），退出码为 1。
- `revision` 是该改动写入后的快照修订号。

### 4. 自动验证对象 `verification` / `last_verification`

```json
{
  "at": "2026-12-15T01:02:00+08:00",
  "status": "passed",
  "source": "change",
  "audit": {"ok": true, "errors": [], "warnings": []},
  "checks": [
    {"name": "冒烟检查", "command": "\"C:\\...\\python.exe\" -c \"print('ok')\"", "status": "passed", "exit_code": 0, "output_excerpt": "ok"}
  ]
}
```

- `source`：`change` / `bug_fix` / `verify`。
- `audit`：结构审计结果（`errors`/`warnings` 为 `{code, message}` 列表）；`ok = 没有 errors`（`pending` 自动验证阶段会跳过“快照即将刷新”的元检查与验证过期提示）。
- `checks`：按 `project.json.checks` 顺序在项目根目录执行的结果；`status` 为 `passed` / `failed` / `timeout`；记录退出码与输出末尾最多 800 字符的 `output_excerpt`。
- 整体 `status=passed` 当且仅当 `audit.ok` 为真且所有项目检查 `passed`；超时或任一失败即 `failed`。
- `change` / `bug fix` 提交改动时会同时运行结构审计 + 项目检查；`verify` 做同样的事但不新增改动记录，只更新 `last_verification` 与快照。

### 5. `bugs.json`

```json
{
  "schema_version": 1,
  "next_id": 4,
  "bugs": [
    {
      "id": "BUG-001",
      "title": "第二章时间线与第一章冲突",
      "detail": "第一章写退潮第三夜，第二章误写为满月夜",
      "severity": "高",
      "status": "fixed",
      "first_seen": "2026-12-10T21:15:00+08:00",
      "first_seen_note": "第二章细纲评审时发现",
      "reported_at": "2026-12-15T01:01:00+08:00",
      "folders": ["正文"],
      "files": ["正文/第001章-潮声.md"],
      "fix": {
        "fixed_at": "2026-12-15T01:02:00+08:00",
        "summary": "补完第二章并修正时间线与第一章退潮第三夜一致",
        "folders": ["正文"],
        "files": ["正文/第002章-铜片.md"],
        "change_id": "CHG-0004",
        "verify_status": "passed"
      },
      "history": [
        {"at": "2026-12-15T01:01:00+08:00", "event": "opened", "note": "..."},
        {"at": "2026-12-15T01:01:30+08:00", "event": "fix_failed", "change_id": "CHG-0003", "summary": "..."},
        {"at": "2026-12-15T01:02:00+08:00", "event": "fixed", "change_id": "CHG-0004", "summary": "..."}
      ]
    }
  ]
}
```

- `first_seen`：Bug 首次出现时间。`bug add` 默认当前时间；若 Bug 实际出现得更早（如评审旧章节时发现），用 `--found-at "2026-12-10 21:15"` 补记真实时间。`first_seen_note` 记录出现场景。
- `fix`：仅 `status=fixed` 时存在；`fixed_at` 是自动验证通过的时间，`summary` 是“已修复什么问题/怎么修的”，`change_id` 关联改动，`verify_status` 固定为 `passed`（由命令在验证通过后写入）。
- 重新打开（`bug reopen`）时会把旧 `fix` 保存到 `history` 的 `reopened.previous_fix`，清空当前 `fix`，`first_seen` 永远不变；再次修复后 `fix.fixed_at` 更新为最新修复时间。

## 四、时间与语言格式

- JSON 与 `changelog.jsonl` 中所有时间均为带时区的 ISO 8601（秒级，如 `2026-12-15T01:02:00+08:00`），由脚本取本机时间自动生成，不手填。
- `state.md` 与 `locate` 输出按项目语言格式化：
  - 中文：`2026年12月15日 01:02`
  - 英文：`Dec 15, 2026 01:02`
  - 其他语言：由参考模板生成的自定义语言包通过 `date_pattern` 与 `months` 定义（如韩语 `2026년 12월 15일 01:02`）；未定义时继承英文。
- `--found-at` 支持 `YYYY-MM-DD HH:MM`、`YYYY-MM-DD`、`YYYY年M月D日 HH:MM` 或完整 ISO 8601；不能晚于当前时间（允许约 60 秒时钟容差）。
- 固定机器文件名（`project.json`、`state.md`、`team.json` 等）不翻译；所有文件夹名、文件名与生成文档文案按首次用户语言适配并锁定（见 `language-packs.md`）。

## 五、命令使用细则

### `change`：文件改动 + 自动验证 + 可选修复 Bug

```text
workspace.py change <项目根> --summary "改了什么" [--file <文件>]... [--folder <文件夹>]... [--artifact <路径[#状态]>]... [--bug-fix <BUG编号>]... [--note "补充说明"]
```

- `--summary` 必填；至少通过 `--file`、`--folder` 或 `--artifact` 指明位置（若只传 `--bug-fix`，自动沿用该 Bug 登记的文件/文件夹）。
- `--file` 必须存在，且位于已登记文件夹内（自动推导其顶层文件夹加入 `folders`）或为已登记的根目录文件（`root_files_allowed`，如单文件大文件任务，不会推导出额外文件夹）。`--folder` 也可显式指定已登记文件夹或系统管理文件夹。
- `--artifact` 同时登记/更新产物（与 `snapshot --artifact` 相同规则）；其顶层文件夹也加入 `folders`。
- `--bug-fix` 指定的 Bug 必须存在且未修复；验证通过则登记修复；失败则保持未修复并追加 `fix_failed` 历史。`--bug-fix` 可重复以一次修复多个 Bug。
- 成功后退出 0；验证失败退出 1（但改动记录、验证失败结果、失败尝试均已写入快照与 changelog，便于定位与重试）。修正后重新运行 `change` 或 `bug fix`。

### `checks`：配置自动验证命令

```text
workspace.py checks add <项目根> --name "单元测试" --command "py -3 -m pytest -q" --timeout 180
workspace.py checks remove <项目根> --name "单元测试"
workspace.py checks list <项目根>
```

- 同名 `add` 会更新命令与超时。命令通过 `shell=True` 在项目根目录执行，编码按 UTF-8 读取（失败也读，退出码为准），超时杀进程并记 `timeout`。Windows 下以 `CREATE_NO_WINDOW` 无窗口方式后台执行，不弹出控制台窗口、不抢占前台焦点。
- 只登记项目可信的验证命令（测试、构建、类型/数据校验、lint 等），不登记会修改仓库、发布或删除文件的命令；命令需要联网或付费额度时先确认授权与稳定性。用户说明 token/词元预算充足或无上限时视为预算已确认，允许进行充分的探索、试验、对比、重构与多轮优化，但预算充足不等于无意义重复，所有投入都应服务于最终效果。
- 修改 `checks` 不会让旧验证结果失效；后续 `change`/`verify` 会按新列表执行并记录。

### `verify`：立即自动验证

```text
workspace.py verify <项目根>
```

- 运行结构审计（忽略即将刷新的元检查）+ 全部 `checks`，写入 `last_verification` 并刷新快照（action `verify`，不新增改动记录）；通过退出 0，失败退出 1。
- 适合批量改动、样张/批量产物落盘后、或交付前最后一次验证。`change` 与 `bug fix` 已自动做同样的事，无需对同一批改动重复运行，除非随后又改了文件或配置。

### `snapshot`：当前清单/计划/产物登记

```text
workspace.py snapshot <项目根> [--phase ...] [--status in_progress|blocked|completed] [--summary ...] [--objective ...] \
  [--done ...] [--doing ...] [--pending ...] [--blocked ...] [--next ...] [--question ...] \
  [--clear doing,pending,...] [--decision ...] [--artifact 路径[#状态]] [--forget-artifact 路径] [--note ...]
```

- 列表参数**传入即整体替换**（可重复传参，空/重复自动清理）；未传的列表保留原值；`--clear` 支持 `done,doing,pending,blocked,next,question`，不能与同名赋值参数同时使用。
- `--decision` 追加关键决策（只增不删，重复忽略）。
- `--artifact` 登记/更新当前真实存在的产物；路径不存在会报错。`--forget-artifact` 移除旧登记（不删除文件，历史仍在 changelog）。
- 每次 `snapshot` 都追加一条进度留痕与 changelog 记录；未给 `--note` 时按项目语言写入默认“刷新状态快照”的进度说明（`state.md` 中按项目语言显示）。
- **不运行项目检查命令**；如果文件在上次验证后又改动过，审计会提示 `W_VERIFICATION_STALE`，需要 `change` 或 `verify`。

### 三个命令的选用

| 场景 | 使用 |
| --- | --- |
| 写入/修改/重命名/删除作品文件 | `change`（自动验证并留痕）；失败修正后再 `change` |
| 修复 Bug | `bug fix` 或 `change --bug-fix`；不要先手动标已修复 |
| 更新计划、清单、阶段、摘要、目标、产物登记 | `snapshot` |
| 只改了代码/文件后想单独重跑自动验证 | `verify` |
| 改了 `rules.md` 第 6 节等手工文档 | `snapshot --note "更新规则：..."` 刷新留痕（内容变化在 `rules.md` 由规则区块审计检查） |
| 登记/更新配置（`domain`/`mode`/`tool`/`checks`/`gate`/`bug add`） | 对应命令自动刷新快照与 changelog |
| 团队需求/预算确认、智能体、任务、状态快照、Bug 派发 | `team config/agent/task/snapshot/bug`；自动写 `team.json`、`state.md` 与 changelog |
| 用户明确同意后清理碎片/测试文件 | `cleanup --target ... --confirm-user "用户原话"`；先 zip（可 `--part-size-mb` 分卷）校验再移入回收站，并自动留痕 |
| 预演清理清单（不执行） | `cleanup --target ... --dry-run` |

## 六、`changelog.jsonl` 与自动区块

- 每行一个 JSON 记录：`at`、`revision`、`action`、`phase`、`summary`、`note`、`files`、`meta`。`action` 包括 `init`、`snapshot`、`change`、`bug_fix`、`verify`、`bug_add`、`bug_reopen`、`checks_add`、`checks_remove`、`domain_add`、`domain_update`、`mode_change`、`tool_scan`、`allow_root_file`、`gate_sample`、`gate_review`、`gate_approve`、`gate_batch_done`、`gate_reset`、`gate_abandon`、`team_config`、`team_agent_add`、`team_task_add`、`team_snapshot`、`team_task_status`、`team_bug_assign`、`cleanup` 等。
- 审计校验 changelog 最后一行的 `revision` 与 `at` 是否等于 `state.json` 的对应字段；不一致说明被手工修改或写入中断。
- `rules.md` 内 `<!-- AUTO:AUTH:START -->…<!-- AUTO:AUTH:END -->`（授权与质量模式）与 `<!-- AUTO:DOMAINS:START -->…<!-- AUTO:DOMAINS:END -->`（文件夹归属表）由脚本维护；`mode`、`domain add/update` 自动同步。不要删除标记或手改区块内部；其余章节（尤其第 6 节）可手工增补。`README.md` 中的 `AUTO:DOMAINS` 表同样自动同步（仅脚本生成的 README；接管已有的 README 不改）。
- `state.md`、`state.json`、`bugs.json`、`asset_gate.json`、`team.json` 不要手工编辑；`changelog.jsonl` 只追加不覆盖。
- `cleanup` 的 changelog `meta` 记录：`targets`、`files`（被清理文件清单）、`total_bytes`、`archives`（压缩包/分卷列表）、`confirm_user`（用户确认原话）、`removed_artifacts`（自动清理的失效产物登记）；`files` 字段为压缩包路径。

## 七、恢复会话 / 交接流程

1. 读系统管理文件夹里的 `state.md`：当前摘要/目标、最近改动（时间/文件夹/文件/验证）、未修复与已修复 Bug、最近自动验证、文件定位索引、下一步与待确认问题。
2. 读 `rules.md`：模式与授权、文件夹边界、项目自定义规则（命名/语言例外/验收）。
3. 读 `tools.md`：工具是否可用；如距上次扫描已久或进入新素材类型，先重新扫描并 `tool` 更新。
4. 读 `changelog.jsonl` 末尾几条了解上下文。
5. 运行 `audit <项目根>` 查看是否有快照过期、验证过期/失败、失效产物或未完成闸门；有则先修复。
6. 用 `locate` 缩小范围后只读相关文件；继续时优先使用 `change`/`bug fix` 等会触发自动验证的命令。

## 八、审计问题与修复

审计（`workspace.py audit`）只做结构与状态一致性检查，**不执行 `checks` 项目命令**；要重跑项目检查请用 `verify` 或 `change`。

| 代码 | 含义 | 修复 |
| --- | --- | --- |
| `E_SNAPSHOT_STALE` | 内容文件（含已登记的根目录文件；生成产物目录与隐藏/缓存目录不计）或系统管理文件（`project.json`、`rules.md`、`bugs.json`、`asset_gate.json`、`team.json`）在快照更新后被修改 | 运行 `change`（若改的是作品文件）或 `verify`/`snapshot` 刷新 |
| `E_STATE_MD_MISMATCH` | `state.md` 与 `state.json`、`team.json` 及文件索引的渲染结果不一致（手改了 state.md，或文件增删改后未刷新） | 运行 `verify` 或 `change`/`snapshot`/`team` 命令重新渲染；不要手改 state.md |
| `E_TOOLS_MD_MISMATCH` | `tools.md` 与快照工具扫描不一致（`verify`/`change` 也会检查） | 用 `tool` 命令重新登记 |
| `E_TRACE_MISMATCH` / `E_TRACE_EMPTY` / `E_TRACE_BAD` | changelog 记录与快照 revision/时间不一致、为空或末行非法 | 用会刷新状态的命令（如 `verify`）重新同步；末行损坏时修复为合法历史，不要删除全部历史 |
| `E_ARTIFACT_MISSING` | 产物登记路径已不存在或非法（重命名/删除后未更新） | `snapshot --forget-artifact <旧路径> --artifact <新路径>#状态` 后刷新 |
| `W_VERIFICATION_STALE` / `E_VERIFICATION_STALE_ON_COMPLETE` | 内容文件（含已登记根目录文件）在上次自动验证之后新增/修改，或从未验证；标准模式下状态为“已完成”时升级为错误 | 运行 `change`（改文件时）或 `verify` |
| `W_VERIFICATION_FAILED` / `E_VERIFICATION_FAILED_ON_COMPLETE` | 最近一次自动验证未通过；标准模式下状态为“已完成”时升级为错误 | 查看 `state.md` 最近验证/`state.json.last_verification` 的错误与失败检查输出，修正后 `verify` 或 `change` |
| `E_TOOL_SCAN_MISSING` | 尚未登记工具扫描 | 先实际扫描，再 `tool --add ...` 登记 |
| `E_PLACEHOLDER` / `W_PLACEHOLDER` | 检测到 TODO/FIXME/TBD/待补/占位符等标记（标准模式为错误，随意模式为警告；草稿/样张/构建等跳过目录除外） | 补完内容并再次验证；确为随意草稿时按授权用 `mode --mode casual --evidence "..."` |
| `E_OPEN_BUGS_ON_COMPLETE` | 标准模式下状态为“已完成”但仍有未修复 Bug（`change`/`verify` 与 `audit` 都会报） | 修复并通过自动验证（`bug fix` / `change --bug-fix`），或经用户明确授权调整状态/模式 |
| `W_OPEN_BUGS` | 存在未修复 Bug 即警告（标准模式且状态为“已完成”时同时报 `E_OPEN_BUGS_ON_COMPLETE` 错误） | 修复并验证或记录处理计划；`--strict` 下警告也失败 |
| `E_BUG_FIX_UNVERIFIED` / `E_BUG_INVALID` | Bug 标为已修复但缺修复时间/修复内容/自动验证通过记录，或状态、编号、时间非法 | 通过 `bug fix`/`change --bug-fix` 正式修复；勿手改 bugs.json |
| `W_RULES_SYNC` | `rules.md` AUTO 授权/文件夹区块与 `project.json` 不一致或标记缺失 | `mode`/`domain update` 触发同步；标记丢失时手工补回标记和内容 |
| `W_OBJECTIVE_MISSING` | 尚未填写创作目标 | `snapshot --objective "..."` |
| `W_STATUS_INCONSISTENT` | 状态为已完成，但进行中或阻塞列表仍非空 | 清理清单或修正状态 |
| `W_UNREGISTERED_DIR` / `W_STRAY_ROOT_FILE` | 顶层文件夹未登记 / 根目录有未登记文件 | 文件夹用 `domain add` 或归位；根文件归位或 `allow-root` 登记原因 |
| `E_DOMAIN_SCHEMA` | `project.json` 的 `domains` 为空或缺失，未登记任何内容文件夹 | 恢复/补全 `domains`（用 `init`/`domain add` 重建登记），勿手改坏结构 |
| `E_DOMAIN_INVALID` | 某条 `domains` 记录为空、含 `/` 或 `\`、以 `.` 开头、等于系统管理文件夹、含 `..`、为绝对路径或重复 | 用 `domain add/update` 维护合法单层文件夹名并去重 |
| `E_MISSING_DOMAIN` | 已在 `project.json` 登记的文件夹在项目根下不存在 | 恢复该文件夹，或修正登记使其与实际结构一致 |
| `E_ROOT_IO` | 无法读取项目根目录（如无权限、路径不可访问） | 检查项目根路径与读取权限后重新运行 |
| `W_GATE_OPEN` / `E_GATE_*` | 样张闸门未完成，或闸门记录异常。`E_GATE_*` 具体含：`E_GATE_STATUS`（记录格式异常或状态未知）、`E_GATE_APPROVAL_INVALID`（批准方式非法）、`E_GATE_SAMPLE_MISSING`、`E_GATE_REVIEW_MISSING`、`E_GATE_APPROVAL_MISSING`、`E_GATE_SELF_APPROVAL`、`E_GATE_BATCH_INCOMPLETE` | 按 `asset-sample-gate.md` 完成/放弃闸门；勿手改 `asset_gate.json` 绕过 |
| `E_TEAM_UNCONFIRMED` | 已登记团队智能体/任务/Bug 派发，但需求完整性或预算未确认 | 先向用户确认，再 `team config --requirements yes --budget yes --note "..."` |
| `E_TEAM_INVALID` | 智能体/任务编号为空或重复、缺角色/范围、任务状态非法、快照不完整 | 用 `team` 命令修正 |
| `E_TEAM_SCOPE_VIOLATION` | 智能体范围重叠/嵌套、任务范围超出智能体范围、非负责智能体写快照、快照文件超出范围、Bug 关联任务归属他人或派发位置（文件/文件夹）不在智能体范围 | 拆分范围或改派给正确智能体，不得越权（见 `agent-team.md`） |
| `E_TEAM_BUG_ROUTE` | Bug 派发引用了不存在的 Bug/智能体/任务，或 Bug 位置非法 | 修正派发记录或用 `team bug assign` 重新派发 |
| `W_TEAM_SCOPE_MISSING` / `W_TEAM_SNAPSHOT_MISSING` | 专属范围路径尚不存在 / 任务已完成但无状态快照 | 创建目录或调整范围 / 让负责智能体提交 `team snapshot` |
| `E_MISSING_FILE` / `E_BAD_JSON` / `E_STATE_SCHEMA` | 管理文件缺失（`project.json`、`state.json`、`state.md`、`rules.md`、`tools.md`、`bugs.json`、`asset_gate.json`、`team.json`、`changelog.jsonl` 等）、JSON 损坏或字段结构异常（`audit`、`verify`、`change` 都会检查管理文件是否缺失） | 从备份/历史恢复或按命令重新生成；先确认项目根与系统管理文件夹未移动 |

> 新鲜度（`E_SNAPSHOT_STALE` 与 `W_VERIFICATION_STALE`）容差约 3 秒，避免同一秒内刚写入文件被误报；超过容忍窗口仍提示，说明快照/验证确实落后于文件修改。
