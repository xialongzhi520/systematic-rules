# 素材样张闸门

本文件规定生图以及类似的视频、音频、3D、建模、音乐等**AIGC 批量生成类素材**的“先获许可、先样张、后批量”流程。

**前置硬规则——AIGC 使用许可**：只要需要使用 AIGC 能力生成照片、视频、建模等类似内容，必须先询问用户是否可以使用 AIGC；**只有用户明确同意、并且当前任务确实需要使用，才可以使用**。如果任务需要但用户没有同意，就**重新规划**，改用不依赖 AIGC 的可行方案（如程序绘制/合成、手工设计、整理已有素材、调整实现方式等），不要擅自调用 AIGC。注意：`self_direct`（随意发挥/自行创作/你决定）只授予创作决策自主权，不等于同意使用 AIGC，仍须单独确认；用户同意后，任何生成类插件/工具存在且任务需要产出多件同类素材时，都必须走本闸门；单件生成也须自行检查后再交付。

## 一、术语与适用

- **素材族**：同一用途、同一风格、同一生成管线的一类素材，如“角色立绘”“场景背景”“封面”“UI 图标”“技能音效”。不同族分开登记、各自过闸。
- **样张**：某个素材族在批量前先只生成的 **1 张**代表性样本；用于验证提示词、风格、尺寸、一致性与工具输出质量。
- **批量**：以获批样张为基准生成的多件素材（或正式成品生成）。批准前不得开始批量。
- **样张文件夹（`sample_dir`）**：记录于 `project.json` 的 `sample_dir`，默认取所用语言包的 `<asset_root>/<sample_dirname>/`：
  - 中文参考模板 `zh.json`：`素材/样张/`
  - English 参考模板 `en.json`：`assets/samples/`
  - 其他语言：按参考模板生成的自定义语言包之 `<asset_root>/<sample_dirname>/`（如韩语 `리소스/샘플/`）
  - 使用 `--plan` 定制文件夹时若未创建 `sample_dir` 对应文件夹，请在首次生成样张前创建它（或在 `rules.md` 第 6 节登记替代的样张文件夹）；样张文件夹随首次使用创建即可
  样张不混入正式成品文件夹；样张文件夹本身也使用项目语言命名（如中文项目不可用 `assets/samples/`）。
- **适用触发**：
  - 需要生成多个同类素材（2 件及以上，或同一模板/提示词族的成组素材）时必须先过样张闸门。
  - 生成 1 件成品时仍需生成后自行查看核对；可把该素材族按 `count=1` 记录完整闸门，至少不能跳过自检。
  - 不涉及生成类工具的手写/手绘/程序绘制素材按普通创作规则处理；若程序批量渲染也属于成组素材，建议同样先自检 1 件再批量。

先决条件（缺一不可）：

0. **已获得用户对使用 AIGC 的明确同意**：向用户确认是否允许使用 AIGC（宜在任务开始时与其他待确认事项一起问清），记录用户原话或明确答复；用户未同意时不得调用 AIGC，任务需要则重新规划并留痕。只有用户同意且确实需要时才进入本闸门后续步骤。
1. 工具清单已登记本次要用的**生成工具**与**查看/检查工具**，状态真实（见 `tool-scan.md`）。生成与查看是两种能力，不能因为“有生图工具”就默认能检查。
2. 已明确用户需求与约束：用途、数量、尺寸/比例/格式、风格参考、必须出现与禁止出现的元素、交付文件夹、命名规范；命名使用项目语言或技术 ID 例外须登记。信息不足时先从用户原话、项目设定、既有素材中整理；仍缺失且影响方向时按 `confirm`/`self_direct` 规则处理。
3. 样张保存到项目内专用样张文件夹（如 `素材/样张/`）；不混入正式成品文件夹 `素材/成品/`、`素材/角色/`、`作品/`。样张文件夹随首次使用创建即可；其路径会出现在 `state.md` 文件定位索引与改动/进度留痕里。

## 二、流程图（文字版）

```text
AIGC 使用许可（先询问用户；未同意 → 重新规划，不用 AIGC）
        │ 用户明确同意且任务需要
        ▼
需求与约束 + 工具扫描
        │
        ▼
   gate sample（只生成 1 张样张并登记）
        │
        ▼
   自行查看 + 逐项核对（真实打开样张）
        │
        ├── 不通过 ──► gate review --result fail ──► 调整后重新 gate sample（仍只 1 张）
        │
        └── 通过 ──► gate review --result pass
                         │
                         ▼
             按用户需求与模式决定用户是否查看/批准
                ├── 需确认且用户要看/需用户决定 ──► 展示样张并询问 ──► 用户同意：approve --via user
                │                                              └── 用户不满意：review --result fail 重做样张
                ├── 用户已授权自主（self_direct）──► 自行核对后 approve --via self
                └── 用户明确说“不用给我看，直接做”──► approve --via user --evidence "用户原话"
                         │
                         ▼
              gate check（已批准才退出 0）──► 以获批样张为基准批量生成
                         │
                         ▼
                  逐项/抽样检查批量结果
                         │
                         ▼
              gate batch-done --count N --checked "抽检结论"
                         │
                         ▼
               verify（将新增样张/批量成品纳入自动验证）
```

## 三、每一步的操作标准

### 第 0 步：询问并确认 AIGC 使用许可

- 在调用任何 AIGC 生成工具（图片/照片、视频、音频、3D 建模、音乐等）之前，先问用户是否可以使用 AIGC；宜在任务开始时与其他待确认事项一起问清。只有用户明确答复同意、且当前任务确实需要，才进入后续步骤。
- 用户明确不同意、或任务需要但用户没有同意：停止规划 AIGC 生成，**重新规划**不依赖 AIGC 的替代方案（程序绘制/合成、手工设计、整理已有素材、调整交付形式等），并用 `snapshot --decision` 或 `change --note` 留痕。
- 用户同意后，在首次 `gate sample --notes` 或状态快照中记录许可依据（例如“已获用户同意使用 AIGC”）；`gate approve --via self` 只能用于用户既授权自主决定、又明确同意使用 AIGC 的情况。

### 第 1 步：只生成 1 张样张并登记

- 一次生成请求只产出 1 张样张。若工具强制一次返回多张（如固定出图 4 格），把其中最接近要求的一张保存并登记为样张，明确说明工具限制，其余输出不得作为批量依据，也不得借此“多挑一”。
- 样张必须是最终要批量素材的同族、同风格、同规格的代表，不要用低分辨率/不同画风/不同角色的图代替样张。
- 保存到项目样张文件夹并命名可追溯（如 `主角立绘-v1.png`、`封面-v2.png`；英文或其他语言项目用项目语言命名，稳定技术名例外写入规则）；登记实际使用的工具/模型、提示词或参数与说明。

```text
workspace.py gate sample <项目根> --family "主角立绘" --path "素材/样张/主角立绘-v1.png" --tool "ImageGen" --prompt "水墨风，青衫青年，半身立绘，透明背景，1024x1024" --notes "第 1 张样张：验证画风、人物特征与手部"
```

（上面以中文项目为例，样张放在 `素材/样张/`；英文参考模板项目放在 `assets/samples/`，其他语言与 `--plan` 定制项目以 `project.json` 的 `sample_dir` 为准。不要混用语言。）

- 路径必须真实存在（文件，不是文件夹）、位于项目内且不能是系统管理文件夹；不存在/目录/越界会报错且不登记。
- 同族只允许在 `sample_failed`（未通过或重置）、`batch_completed`（开新批次）、`abandoned`（重新启用）或首次登记时调用 `sample`。`sample_generated`（待自检）、`sample_passed`（待批准）、`batch_authorized`（已批准待批量）状态下直接再 `sample` 会被拒绝——必须先走 `review --result fail` 或 `reset`。
- 登记成功后闸门状态为 `sample_generated`：**还没有资格批量**。`gate` 命令会更新快照、状态表与进度留痕；新增的样张文件需要随后 `verify` 才能通过自动验证新鲜度检查（`audit` 在未验证时会提示 `W_VERIFICATION_STALE`）。

### 第 2 步：自行查看并逐项核对

必须用真实可用的查看/图像理解工具打开刚保存的样张文件，而不是用提示词、文件名或想象判断。无法查看时见第六节。

核对清单（按素材类型取适用项，在 `--notes` 写明具体依据）：

| 维度 | 检查点 |
| --- | --- |
| 需求还原 | 主体数量、身份/年龄/发型/服装/配饰/道具、动作、场景、氛围是否符合用户设定与项目档案（人物档、世界设定、风格指南） |
| 风格一致 | 画风、材质、笔触、配色、光影、渲染程度是否与用户要求及既有素材一致；不串画风、不偏暗/过艳 |
| 构图与规格 | 画幅比例、分辨率、透明背景/留白、主体位置与安全区、裁切是否合理；文件格式与命名是否符合规格 |
| 细节质量 | 手部/肢体数量与结构、五官对称与眼神、物体透视与几何、文字/标志拼写、边缘融合、重复纹理、噪点模糊 |
| 异常与合规 | 多余肢体/手指、融合畸形、乱码文字、水印/签名/边框、侵权角色或真实人物肖像、违规或令人不适内容 |
| 资产可用性 | 文件能正常打开、大小/位深/通道正确、没有损坏；命名与存放路径符合规范；可复现的提示词/参数已记录 |
| 一致性（多角色/连续素材） | 与已获批样张/角色设定表/前一批素材的服装、比例、配色、世界观元素一致 |

结论登记：

```text
# 通过示例
workspace.py gate review <项目根> --family "主角立绘" --result pass --notes "青衫半身像、水墨风、透明底、1024x1024 均符合设定；双手五指正常、无文字水印、五官与人物档一致"

# 未通过示例
workspace.py gate review <项目根> --family "主角立绘" --result fail --notes "左手六指且袖口融合；整体偏灰不符合水墨清透基调；需固定 1024x1024 透明底"
```

- `pass` 仅允许从 `sample_generated` 进入 `sample_passed`；`fail` 可从 `sample_generated` 或 `sample_passed`（例如用户查看后否决）进入 `sample_failed`。
- 未通过后必须调整提示词/参数/工具，再调用 `sample` **重新只生成 1 张**；轮次自动递增（第 2 轮、第 3 轮……），历史保留在 `asset_gate.json`。
- 不要先批量生成几张再挑一张补登“样张”；不要对已知有问题的样张写 pass。
- 如果样张暴露的是代码/配置/文档问题（如素材规格表写错），应另外用 `bug add` 记录问题并在修正文件后 `bug fix`/`change` 验证，而不是只改样张备注。

### 第 3 步：确认用户是否查看，并取得批准

自检通过（`sample_passed`）后，按用户需求与当前 `autonomy` 决定：

| 情形 | 是否展示/等待 | 动作与命令 |
| --- | --- | --- |
| `confirm` 模式，用户没有说“不用给我看”，且风格/内容需要用户判断或用户此前希望看样张 | **展示当前样张并等待**：给出样张文件路径（可按界面能力附预览图），简要说明自检结论与需要确认的点，问一个聚焦问题，如“这张样张是否符合预期，可以按它批量吗？” | 用户明确同意 → `gate approve --via user --evidence "用户回复：样张可以，按这个批量"`；用户提出修改/否决 → `gate review --result fail --notes "用户意见：……"` 后重出 1 张；用户未回复前**不得批量** |
| `confirm` 模式，用户针对本次明确说过“不用给我看，直接做/批量吧” | 无需展示等待，但必须记录用户原话作为依据 | `gate approve --via user --evidence "用户说：不用给我看，直接做"` |
| `self_direct` 模式（用户说“随意发挥/自行创作/你决定/不用问我”等） | **不要询问是否查看，不要要建议，不要等待**；自己就是审批者 | 自检通过后 `gate approve --via self --evidence "用户已授权自行决定（用户原话：……）；样张逐项复核通过"`，随后继续批量 |
| 用户之前要求看样张，后来明确说“你自己决定不用给我看” | 以最新表述为准，将自主授权更新后再按自主处理 | `mode --autonomy self_direct --evidence "用户说：……"` → `gate approve --via self --evidence "……"` |
| 用户说“先给我看样张再说”，但之前是自主模式 | 用户最新要求优先，改回确认模式并展示等待 | `mode --autonomy confirm --evidence "用户说：先给我看样张再说"` → 展示 → 等回复 → `--via user` |

- `approve --via self` 只在项目 `autonomy=self_direct` 时允许；在 `confirm` 模式下会报错，防止绕过用户确认。
- `approve` 只允许从 `sample_passed` 进入 `batch_authorized`；`--evidence` 不能为空，写清具体依据（用户原话或自主依据+自查结论）。
- 展示样张时不要用“我猜您会喜欢”代替确认；在 `self_direct` 模式下则相反，不要再把“要不要看看”抛回给用户。
- 审批与授权记录同时进入快照进度留痕与 `asset_gate.json.history`，状态表按项目语言显示“用户确认 / 自主批准”（英文 User approved / Self-approved，等）。

### 第 4 步：获批后批量生成

```text
# 建议先检查闸门是否真的允许批量（退出码 0 才可批量）
workspace.py gate check <项目根> --family "主角立绘"
```

- 只有 `batch_authorized` 时 `gate check` 才返回 0；其他状态返回 1 并说明当前状态。`sample_generated`、`sample_passed` 状态下都禁止批量。
- 批量必须以获批的当前样张为基准：保持提示词核心描述、风格、模型/参数、尺寸一致；不得中途换画风、换角色设定或换模型。批量素材命名与落盘到正式目标文件夹（如 `素材/角色/`、`素材/成品/`；英文 `assets/characters/`），不覆盖样张文件夹中的证据文件；新子文件夹同样使用项目语言。
- 数量大时可以分批调用生成工具，但每次产出后都要检查工具是否报错、返回是否完整；失败的生成不计入成功数量，不拿残缺文件充数。
- 若批量过程中发现大面积偏离样张（风格漂移、角色不一致），停止继续生成，保留记录；必要时 `gate reset --reason "批量偏移：……"` 后重走样张闸门，而不是硬着头皮交差。若属于生成bug造成固定缺陷，可按需 `bug add` 记录并在流程/提示词修复后验证。

### 第 5 步：批量后抽检并登记完成

- 批量完成后必须检查产物：数量齐全、可打开、与获批样张一致（主体、画风、比例、配色、关键细节）、命名与文件夹正确、没有畸形/乱码/水印/异常。少量可全检；数量大时按类型/角色/镜头覆盖抽检并说明范围；高风险素材（封面、主角、带文字）建议全检。
- 记录实际通过的数量（`--count`）、抽检结论（`--checked` 必填）、批量产物位置或清单（`--outputs`）与补充说明（`--notes`）：

```text
workspace.py gate batch-done <项目根> --family "主角立绘" --count 12 \
  --checked "12 张全部打开正常；逐张核对主角发色/青衫/腰牌一致，无六指、无乱码、无水印，透明底 1024x1024；命名 主角-idle-01~12 符合规范" \
  --outputs "素材/角色/主角立绘/" \
  --notes "以第 2 轮样张为基准生成，2 张首次生成失败已重试后通过"
```

- `batch-done` 仅允许从 `batch_authorized` 进入 `batch_completed`；`--count` 必须为正整数，`--checked` 不能为空。完成后闸门关闭，审计不再提示该族未完成。
- **自动验证**：新生成的样张与批量成品文件在 `last_verification` 之后落盘，`audit` 会提示 `W_VERIFICATION_STALE`；运行 `workspace.py verify <项目根>` 重新执行结构审计与 `checks` 项目检查后，验证结果写入 `state.md`“最近一次自动验证”，之后 `audit` 才不带验证过期告警。若需要把关键成品登记为产物，使用 `snapshot --artifact "素材/角色/主角-idle-01.png#已抽检"`（或批量目录）。
- 若之后要生成新的一批（无论是否同一风格），可直接再次 `gate sample` 开新一轮（`round` 递增，旧的批准/批量结论被清空，历史保留在 `history` 中）；若需求/风格在“已批准但尚未批量”阶段发生变化，须先 `gate reset --reason "..."` 再重新出样张，不能沿用旧批准。

### 第 6 步：重置与放弃

```text
# 需求/风格变化、用户否决、样张作废：重置后重新出 1 张样张
workspace.py gate reset <项目根> --family "主角立绘" --reason "用户改为现代都市风，原水墨样张作废"

# 不再需要该素材族或放弃该方案：明确关闭，避免审计持续报未完成
workspace.py gate abandon <项目根> --family "封面" --reason "用户确认本期不需要封面"
```

- `reset` 任何已有素材族状态均可执行，转为 `sample_failed`，清空当前批准/批量/自检结论（历史保留），之后重新 `sample`。
- `abandon` 将素材族标为 `abandoned`；如重新需要，可从 `gate sample` 重新启用。
- 不能通过手工编辑 `asset_gate.json` 绕过状态；审计会校验样张存在、自检通过、批准方式合法、批量记录完整，并捕获非法篡改。

## 四、完整状态机

| 当前状态 | 含义 | 允许的下一步 |
| --- | --- | --- |
| 未登记（无记录） | 尚未开始 | `sample`（首次样张） |
| `sample_generated` | 已生成 1 张样张，待自检 | `review --result pass` → `sample_passed`；`review --result fail` → `sample_failed`；`reset` → `sample_failed`；`abandon` → `abandoned` |
| `sample_failed` | 自检未通过或已重置，待重做样张 | `sample`（新一轮，仅 1 张）；`abandon` → `abandoned` |
| `sample_passed` | 自检通过，待确认查看/批准 | `approve --via user` 或（`self_direct` 时）`approve --via self` → `batch_authorized`；`review --result fail`（如用户否决）→ `sample_failed`；`reset` → `sample_failed`；`abandon` → `abandoned` |
| `batch_authorized` | 已获批准，可批量 | `gate check` 返回 0；`batch-done` → `batch_completed`；`reset` → `sample_failed`；`abandon` → `abandoned` |
| `batch_completed` | 批量完成并已登记抽检 | 新一轮 `sample`（`round` 递增）→ `sample_generated`；`reset` → `sample_failed`；`abandon` → `abandoned` |
| `abandoned` | 已明确放弃 | 重新启用 `sample` → `sample_generated`；`reset` → `sample_failed` |

常用拒绝情形（命令会报错且不改变状态）：

- 在 `sample_generated` / `sample_passed` / `batch_authorized` 状态直接 `sample`：先完成自检/批准，或 `review --result fail` / `reset`。
- 对没有自检通过记录的样张 `approve`：先 `review --result pass`。
- `confirm` 模式下 `approve --via self`：先展示样张取得用户同意用 `--via user`，或用户明确授予自主后用 `mode --autonomy self_direct --evidence "..."` 再 `--via self`。
- 未获批就 `batch-done`：先完成审批与真实批量。
- `batch-done` 的 `--checked` 为空或 `--count` 小于 1：补齐真实数量与抽检结论。

## 五、多素材族与示例

- 每个素材族独立走闸门：例如 `主角立绘` 已 `batch_completed`，`场景背景` 仍需从 `sample` 开始；不要用 A 族的批准去批量 B 族。
- 素材族名称保持稳定、语义清晰（`角色立绘-林砚`、`场景-镜海观测塔`、`UI图标-通用`）；同一族内风格或用途变了就重置或开新族。名称沿用用户/项目语言即可。
- `asset_gate.json` 中 `active_family` 只表示最近操作的素材族，不会让其他族自动获得批准。

### 示例 A：confirm 模式，用户希望看样张

```text
# 1. 扫描工具：生图与查看图片均可用（略，见 tool-scan.md）
# 2. 只生成第 1 张样张并登记（中文项目样张路径为 素材/样张/...）
workspace.py gate sample <项目根> --family "封面" --path "素材/样张/封面-v1.png" --tool "ImageGen" --prompt "..." --notes "第 1 张样张"
# 3. 自行查看后发现文字乱码、构图偏右 → 不通过
workspace.py gate review <项目根> --family "封面" --result fail --notes "标题错字，主体偏右挤占标题区；需重排构图并去掉随机文字"
# 4. 调整后只重新生成 1 张
workspace.py gate sample <项目根> --family "封面" --path "素材/样张/封面-v2.png" --tool "ImageGen" --prompt "修正版..." --notes "第 2 张样张"
# 5. 自行查看通过
workspace.py gate review <项目根> --family "封面" --result pass --notes "构图、标题（由后期排版不交由模型）、色调与规格均通过；无乱码/水印"
# 6. 展示给用户并等待回复；用户说“可以，按这个做”后登记
workspace.py gate approve <项目根> --family "封面" --via user --evidence "用户回复：可以，按这个做"
# 7. 检查 → 批量 → 全部检查后登记 → 自动验证
workspace.py gate check <项目根> --family "封面"
workspace.py gate batch-done <项目根> --family "封面" --count 3 --checked "3 种尺寸全部打开正常、与 v2 样张构图/配色一致、标题由后期叠加无错字、无水印" --outputs "素材/成品/封面/"
workspace.py verify <项目根>
```

### 示例 B：self_direct 模式（用户说“随意发挥自行创作，不需要我给建议”）

```text
# 1. 记录自主授权（质量仍为标准模式）
workspace.py mode <项目根> --autonomy self_direct --evidence "用户说：随意发挥自行创作，不需要我给建议"
# 2. 样张 v1 自检未通过 → 重做 v2 → 自检通过
workspace.py gate sample <项目根> --family "主角立绘" --path "素材/样张/主角-v1.png" --tool "ImageGen" --prompt "..." --notes "第 1 张样张"
workspace.py gate review <项目根> --family "主角立绘" --result fail --notes "服装与人物档不符、手部异常"
workspace.py gate sample <项目根> --family "主角立绘" --path "素材/样张/主角-v2.png" --tool "ImageGen" --prompt "..." --notes "第 2 张样张"
workspace.py gate review <项目根> --family "主角立绘" --result pass --notes "人物特征、服装、比例、尺寸、手部与无水印全部通过"
# 3. 不问用户、不等待，直接自主批准
workspace.py gate approve <项目根> --family "主角立绘" --via self --evidence "用户已授权自行决定并已明确同意使用 AIGC（原话：随意发挥自行创作，不需要我给建议）；v2 逐项复核通过"
# 4. 检查并批量 12 张 → 抽检 → 登记 → 自动验证
workspace.py gate check <项目根> --family "主角立绘"
workspace.py gate batch-done <项目根> --family "主角立绘" --count 12 --checked "12 张全部打开正常；与 v2 样张风格、比例、服装、配色一致；无畸形、乱码、水印；命名规范" --outputs "素材/角色/主角立绘/"
workspace.py verify <项目根>
```

## 六、工具缺失或受限时

- **没有生成工具**：不要假装调用，也不要用占位图/空白文件冒充素材。记录 `生图=不可用` 与备注；若任务必须生成素材，写入快照待办/阻塞并向用户说明；若可用其他真实方式（如代码绘制 SVG/像素图且满足需求），可作为实际方案执行并如实登记所用工具。
- **有生成工具但无法查看/理解图片**：不能完成“自行查看样本是否符合要求”的责任，禁止 `review --result pass` 造假和 `approve --via self` 盲批。可尝试的真实替代：生成工具本身直接把图像返回给模型查看（以实际能力为准）、用浏览器/查看器截图并检查、转换为可检查形式等；若仍不能自行检查，向用户说明限制并把需要查看的内容/文件交给用户确认，走 `confirm` 并由用户给出结论（记录用户意见）。把查看能力记入 `tools.md`，不要事后悄悄改成可用。
- **配额/尺寸/格式受限**：先确认工具限制，必要时在样张阶段验证能否满足规格；不能满足用户硬性规格时如实说明，不批量后再补救。
- **工具生成的元数据**：可用的话在 `--prompt`、`--notes` 或工作记录中保存模型名、关键参数、seed 等，便于复现与排查；不要把 API 密钥写入任何记录。
- **发现的缺陷**：生成工具/提示词/规格文件导致的遗留问题若当期无法修复，用 `bug add` 记录未修复 Bug 与位置，不隐瞒；修复后走 `bug fix`/`change` 自动验证。

## 七、审计与常见错误

- 样张阶段尚未完成时，`audit` 会给 `W_GATE_OPEN` 警告；交付前应完成全部所需素材族的 `batch-done`，或对放弃的素材族 `abandon`。
- 新增样张/批量成品后未运行 `verify`：`audit` 给 `W_VERIFICATION_STALE` 警告（`state.md` 最近验证时间早于新文件）。运行 `verify` 或相应的 `change` 即可消除；有失败项时先修复。
- 样张文件被删除/移动而 `asset_gate.json` 仍登记旧路径 → `E_GATE_SAMPLE_MISSING`：恢复文件或按正确流程重走。
- 已批准/批量状态缺少自检通过、批准依据，或在非自主授权下出现 `via=self` 批准 → `E_GATE_REVIEW_MISSING` / `E_GATE_APPROVAL_MISSING` / `E_GATE_SELF_APPROVAL`。
- `batch_completed` 缺少有效数量或 `checked` 结论 → `E_GATE_BATCH_INCOMPLETE`。
- 素材族记录格式异常或状态不在合法枚举内 → `E_GATE_STATUS`；批准记录 `via` 既不是 `user` 也不是 `self` → `E_GATE_APPROVAL_INVALID`（通常是被手工篡改，勿手改 `asset_gate.json`，按流程重新过闸）。
- 任何 `gate` 写操作都会按项目语言自动刷新快照、更新 `state.md` 的闸门表并追加 changelog；样张/批量成品落盘后请运行 `verify`（如需登记产物再用 `snapshot --artifact ...`），最后 `audit` 确认无错误与未处理警告。
