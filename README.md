# 系统化规则（systematic-rules）

任何创作任务的规范化管理底座（CodeBuddy / Claude Code 等支持 Agent Skills 的环境可用）。

用于解决创作项目文件杂乱、进度与改动难追踪、Bug 遗漏、AIGC 素材授权与质量失控、多智能体协作越权等问题。当前版本：**v3.24.0**。

## 核心能力

- **先询问再动手（开头全权限/随意发挥除外）**：大部分操作前先征得用户同意——查看当前文件夹内容、扫描可用插件/工具/Skill/环境、读取或修改文件、开始创作等；若用户在这段对话开头已明确“开启全部权限/全部允许/随意发挥/不用问我”，则视为预授权常规操作，直接扫描推进（AIGC 与清理仍按各自规则明确确认）。
- **先贴合当前类型与载体**：创作先看需求、类型、载体与受众——网页游戏要做成游戏（游戏 UI、操作反馈、游玩节奏），不能做成品牌官网或信息堆砌页；小说、网文、剧情遵循类型叙事习惯（人物、情节、环境自然推进），不强制逻辑闭环、不刻意句句金句或塞交代信息、不硬套严肃文学腔；其他类型同理，与用户明确要求冲突时以用户要求为准。同时重视**新鲜感与重复度**：任何创作（小说、游戏等）被同类作品套用同一模板或照搬爆款后，受众看多了会腻——避免照搬最常见模板或重复旧作；但也不为“反模板/反 AI 味”把本来自然、唯一合适的表达或设计硬改成别扭奇怪的形式。
- **简单可靠，先核心后装饰**：优先用简单、可靠的方法实现最佳效果，不为复杂而复杂；先保证核心体验、结构清晰与整体完成度，再做视觉装饰和细节美化。
- **有疑问先确认、操作不越界**：对用户需求或提供的内容有疑问时直接向用户确认、不凭空猜测；默认只在当前对话与当前项目文件夹内使用、保存、修改内容，不随意改动其他目录或全局配置。
- **最终视觉以 1080P 为最低基准，最后亲自在 1080P 下比对**：最终需要显示在屏幕上供人使用或观看的成品（网站/网页/小程序、游戏画面与 UI、可视化看板、视频成片、海报/宣传图、演示文稿等），以 1920×1080（竖屏 1080×1920）作为最低设计与交付基准（可向上适配 2K/4K 或更大屏）；最终布局、字体、图标与素材分辨率按此基准设计，不以 720P 或小画布交付（用户明确要求更低或设备硬限制时说明取舍）。前期开发、测试与草稿不强制 1080P；但最后亲自查看成品效果时，必须在 1080P 下实际预览/截图/运行比对，包括各类素材放到画面/界面上的实际效果。
- **重要设计多方案比较、善用网络资源**：重要设计先做多个候选方案并比较，再择优或融合优点；不未经比较就直接采用最保守、最容易实现的方案，尽可能追求高创作质量（除非几乎不可能完成或用户给了时间限制）；开发中可随时上网查资料、参考开源项目与技术方案，合法合规借鉴并逐步打磨，关键取舍与来源留痕。**大批量网上查询或核实交给团队专业调研智能体**，只回传摘要与来源，主代理只读文本；主代理专注策划、审核、传话协调与拼接，各子智能体只接收与自身模块相关的信息、只输出本模块相关内容，不倾倒无关网页与杂乱信息，避免上下文塞满与幻觉；后续同类需求继续发回同一调研智能体，长期由它负责。
- **新对话首次启用与能力扫描**：每个新对话第一次回复就启用本技能（只做概念解释、不产出作品或文件的问答不启用）；创作前先扫描当前已启用且可用的插件、工具、Skill、连接器与运行环境，确认后续可用的选择；同一对话启用过一次后按情况继续使用。
- **语言与命名**：新项目按用户首次发言语言创建并锁定文件夹与文件名；其他语言参考 `zh.json`/`en.json` 现场生成自定义语言包；已有工作文件夹沿用当前文件夹语言、不改名。
- **需求定制文件夹**：`init --plan <规划.json>` 按用户需求生成文件夹规划，不套固定模板（建模、作文、数学计算、教育视频、RPG/解谜/模拟经营等各类玩法游戏均可定制）；所有设计要详细、准确、可执行，不模糊描述；模板只是起点，按任务自适应调整，不为套模板导致文件杂乱。
- **状态快照与留痕**：文件夹内创作（含接管/继续已有工作文件夹）必写 `state.md`/`state.json` 状态快照；单文件且改动不大时可例外，但文件大或修改多时同样写快照。`change` 自动验证、`locate` 快速定位、`verify`/`audit` 收尾检查；提供 [状态快照模板](references/state-snapshot-template.md)（按文件登记状态与 Bug/修复/清理时间线）。
- **Bug 闭环**：登记首次出现时间，只有自动验证通过才记录修复时间与修复内容。
- **AIGC 许可与样张闸门**：使用 AIGC 前必须先询问用户，只有用户明确同意且任务确实需要才可使用（未同意则重新规划）；获批后每个素材族先生成一张样张、自检并获批后再批量。
- **团队智能体规范**：专属智能体 = 原本负责该项目/模块的智能体；明确专属范围（写入/产出范围，不可越权改动，跨范围只读须任务列明清单）、任务与状态快照、Bug 派发、主代理负责策划、审核、传话协调与拼接。
- **长篇小说团队参考**：长篇/网文连载可按需参考 `references/novel-team.md`——主编/架构师/执笔/独立审核/档案员/文风锚定/市场侦察员、设定两态（已落地/未落地，终裁入库才算落地）、冲突优先级、审核六项与解释三问、反 AI 味纪律（看重复度与新鲜感、不过度校正）、市场接受度调研（看当下接受度与周期，不机械追热点也不禁旧情节）、日常档/关键档、人类反馈通道、停手信号与每卷校准归档。
- **尽早询问与直接简洁**：关键决策在任务开始时一次问清；回答默认直接、简洁、准确。
- **预算与执行**：预算充足/无上限时允许充分探索、试验、对比、重构与多轮优化；目录整洁；测试构建等默认后台运行。
- **交付前清理**：先询问用户，同意后先压缩为 zip（过大分卷）并校验，再移入系统回收站（不永久删除）。

## 安装

将本仓库内容放到以下目录（或解压 `systematic-rules.zip`）：

```text
~/.codebuddy/skills/systematic-rules/
```

Windows 示例：`C:\Users\<用户名>\.codebuddy\skills\systematic-rules\`

## 快速开始

```text
# 1. 初始化工作区（首次用户语言 + 需求定制文件夹规划）
py -3 -X utf8 scripts/workspace.py init <项目根> --name "项目名" --plan "<规划.json>" --lang zh --objective "创作目标与验收范围"

# 2. 扫描并登记工具、配置自动验证
py -3 -X utf8 scripts/workspace.py tool <项目根> --replace-all --add "文件读写|文件|可用|读写|Read/Write"
py -3 -X utf8 scripts/workspace.py checks add <项目根> --name "测试" --command "..."

# 3. 修改文件后记录并自动验证
py -3 -X utf8 scripts/workspace.py change <项目根> --summary "改了什么" --file "<改动文件>"

# 4. 交付前收尾
py -3 -X utf8 scripts/workspace.py verify <项目根>
py -3 -X utf8 scripts/workspace.py audit <项目根>
```

> Windows 上 `python` 不可用时用 `py -3 -X utf8`；其他平台用 `python3`。仅依赖 Python 3.8+ 标准库。

## 目录结构

```text
systematic-rules/
├── SKILL.md                    # 技能主文档（硬规则、工作流、命令速查、反模式）
├── README.md                   # 仓库说明
├── references/
│   ├── language-packs.md       # 语言包与文件夹本地化
│   ├── blueprints.md           # 需求驱动的文件夹规划与演进
│   ├── snapshot-and-trace.md   # 状态快照、改动记录与自动验证
│   ├── state-snapshot-template.md # 状态快照模板（文件登记 + 逐文件 Bug/修复时间线）
│   ├── tool-scan.md            # 工具扫描规范
│   ├── quality-and-autonomy.md # 质量、授权与交付标准
│   ├── asset-sample-gate.md    # AIGC 使用许可与素材样张闸门
│   ├── agent-team.md           # 团队智能体协作与交付前清理规范
│   └── novel-team.md           # 长篇小说/网文连载团队协作参考
├── scripts/
│   └── workspace.py            # 工作区管理 CLI（init/change/verify/team/cleanup/audit 等）
└── assets/
    └── locales/
        ├── zh.json             # 中文参考模板
        └── en.json             # 英文参考模板
```

## 参考文档

- [SKILL.md](SKILL.md)：技能完整规则与工作流
- [references/language-packs.md](references/language-packs.md)
- [references/blueprints.md](references/blueprints.md)
- [references/snapshot-and-trace.md](references/snapshot-and-trace.md)
- [references/state-snapshot-template.md](references/state-snapshot-template.md)
- [references/tool-scan.md](references/tool-scan.md)
- [references/quality-and-autonomy.md](references/quality-and-autonomy.md)
- [references/asset-sample-gate.md](references/asset-sample-gate.md)
- [references/agent-team.md](references/agent-team.md)
- [references/novel-team.md](references/novel-team.md)
