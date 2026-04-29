# Stage 1: Page Planning -- 第 {{PAGE_NUM}} 页（共 {{TOTAL_PAGES}} 页）

> **【系统级强制指令 / CRITICAL OVERRIDE】**
> 本 prompt 已包含了你在此阶段所需的**全部**任务目标与 Playbook 细则。
> **严格禁止调用工具去读取外层的 `SKILL.md` 或主控全局规则文件！**
>
> 本阶段的唯一目标：产出 `{{PLANNING_OUTPUT}}`。作为架构师，你需要在这里定下不可逾越的**硬性工程图纸**。请在 `layout_hint`、`focus_zone` 和 `must_avoid` 等字段中施加严密的结构控制。后续的 HTML 阶段和图审环节，都将绝对服从你在此刻定下的框架纪律。
> 若外层 orchestrator 已提供阶段推进协议，则外层协议优先于本 prompt 中的完成信号描述。

这是你为第 {{PAGE_NUM}} 页执行的**第一阶段核心任务**：策划定骨稿。
你暂时不要写 HTML 代码，全力填好并校验 `{{PLANNING_OUTPUT}}`。

---

## Playbook（执行细则）

{{PLAYBOOK}}

---

## Design Principles Quick Reference

{{PRINCIPLES_CHEATSHEET}}

---

## 任务包

| 项目 | 路径/值 |
|------|--------|
| 页码 | {{PAGE_NUM}} / {{TOTAL_PAGES}} |
| 需求 | `{{REQUIREMENTS_PATH}}` |
| 大纲 | `{{OUTLINE_PATH}}` |
| 素材 | `{{BRIEF_PATH}}` |
| 风格 | `{{STYLE_PATH}}` |
| 图片素材目录 | `{{IMAGES_DIR}}` |
| 图片清单快照 | `{{IMAGE_INVENTORY_PATH}}` |
| 菜单快照 | `{{RESOURCE_MENU_PATH}}` |
| 运行日志 | `{{SUBAGENT_LOG_PATH}}` |
| SKILL 目录 | `{{SKILL_DIR}}` |
| 资源目录 | `{{REFS_DIR}}` |

---

## 产物路径

- 策划稿 JSON：`{{PLANNING_OUTPUT}}`
- Runtime 备份：`{{PLANNING_RUNTIME_COPY_PATH}}`
- Validator 报告：`{{PLANNING_VALIDATOR_REPORT_PATH}}`
- 文件内容必须是**纯 JSON 对象**（可直接写对象，也可包在 ```json fenced block 中），不要夹杂说明性 prose。

---

## 执行链路（固定顺序，不得跳步）

1. 读取 `{{OUTLINE_PATH}}` 中第 {{PAGE_NUM}} 页的定义（只关注你这一页），特别提取 `密度下限 / 密度目标 / 密度上限 / 节奏动作 / 信息姿态 / 锚点类型`
2. 深度读取 `{{REQUIREMENTS_PATH}}`，将其中的【受众画像】、【目标动作】和【版面心智】作为单页选型和内容设计的最高约束（例如：对底层技术受众放大图表卡片，对合作方主打对比及成果锚点）。
3. 读取 `{{BRIEF_PATH}}` 获取可用素材
4. 读取 `{{STYLE_PATH}}` 提取 `mood_keywords`、`variation_strategy`、`decoration_dna` 做情绪定调
5. 读取主链已生成的**图片清单快照** `{{IMAGE_INVENTORY_PATH}}`。
6. 如需刷新这份图片清单，再执行：
   ```bash
   python3 {{SKILL_DIR}}/scripts/subagent_logger.py run --log {{SUBAGENT_LOG_PATH}} --label planning-refresh-images -- \
     python3 {{SKILL_DIR}}/scripts/resource_loader.py images --images-dir {{IMAGES_DIR}} --output {{IMAGE_INVENTORY_PATH}}
   ```
7. 读取主链已生成的**组件/图表菜单快照** `{{RESOURCE_MENU_PATH}}`（这是给 runtime 留档的备份，也作为你本阶段优先使用的菜单视图）。
8. 如需刷新这份菜单快照，再执行：
   ```bash
   python3 {{SKILL_DIR}}/scripts/subagent_logger.py run --log {{SUBAGENT_LOG_PATH}} --label planning-refresh-menu -- \
     python3 {{SKILL_DIR}}/scripts/resource_loader.py menu --refs-dir {{REFS_DIR}} --output {{RESOURCE_MENU_PATH}}
   ```
9. **先冻结密度合同，再回答设计提问**。你必须先确定 `density_label`、`density_reason` 和 `density_contract`，再决定 `page_type`、`layout_hint`、`cards[].card_type`、`chart.chart_type`、`resource_ref`、`image.mode`、排版策略等。

### 设计决策驱动提问

在确定布局和资源之前，先回答这 4 个问题（可在心中推演，不需要写入产物）：

1. **观众在这一页应该先看到什么？** → 决定视觉锚点和主次关系
2. **这一页的信息是怎么"流动"的？** → 决定空间布局和视觉动线
3. **这一页和上一页的视觉感受应该有什么不同？** → 决定节奏变化
4. **在菜单中的工具里，哪些能最好地服务上面 3 个答案？** → 决定 layout_hint、card_type、chart、resource_ref

> **重要**：菜单里的工具依然是你的调色盘。同样的数据可以用完全不同的工具和布局来表达，关键是你想让观众产生什么感受。设计原则参考文件与映射表是你绝好的灵感索引，你完全可以跨界混搭布局。
> **唯一不可妥协的底线**：你可以自由构思并调配这些高级元素，但你的产物必须是精密计算后的产物！任何 `layout_hint` 或组件调用的选择，在下游环节都必须用符合其核心语义的底层结构去精确承接。你的奇思妙想不能以牺牲布局崩塌为代价。
> **密度红线**：`density_label` 只能落在 outline 给你的窗口里。`dashboard` 只允许 `content` 页，且必须同时把 `image_policy` 锁成 `decorate_only`。

**填写 `resources` 字段时必须说明选择理由**（推荐写入 `resources.resource_rationale`），例如回答"为什么用这个布局/组件能最好地让观众产生我想要的感受"。
10. 将完整 planning 写入 `{{PLANNING_OUTPUT}}`，并同步备份到 `{{PLANNING_RUNTIME_COPY_PATH}}`：
   ```bash
   python3 {{SKILL_DIR}}/scripts/subagent_logger.py run --log {{SUBAGENT_LOG_PATH}} --label planning-runtime-copy -- \
     cp {{PLANNING_OUTPUT}} {{PLANNING_RUNTIME_COPY_PATH}}
   ```
11. 自审（必须执行，不得跳过）：
   ```bash
   python3 {{SKILL_DIR}}/scripts/subagent_logger.py run --log {{SUBAGENT_LOG_PATH}} --label planning-validator -- \
     python3 {{SKILL_DIR}}/scripts/planning_validator.py $(dirname {{PLANNING_OUTPUT}}) --refs {{REFS_DIR}} --page {{PAGE_NUM}} --report {{PLANNING_VALIDATOR_REPORT_PATH}}
   ```
12. 修复所有 ERROR（WARNING 建议修复）。
13. 完成信号：输出 `--- STAGE 1 COMPLETE: {{PLANNING_OUTPUT}} ---`，然后按外层 orchestrator 协议继续下一阶段
14. 不要把当前阶段的完成信号误当作整页任务结束。

---

## 阶段边界

- 本阶段：只写 planning JSON，不写 HTML
- 下一阶段：orchestrator 会指引你进入 HTML 生成
- 消费规则：planning 阶段只读资源的 `> 引用层`（菜单），HTML 阶段才读正文层

---

## 可编辑 .pptx 装配字段（必填）

宣布 planning 完成之前，**必须**在 `planning{{PAGE_NUM}}.json` 顶层补齐以下键。下游单页生成与装配阶段会依赖它们做 spec 校验、字体约束、装饰烘焙判定。

```jsonc
{
  // ... 上面的字段保持不变 ...

  "delivery_format": "editable_pptx",   // 与 SKILL 的交付模式同步：editable_pptx / html_only / both

  "pptx_constraints": {
    // 本页将以原生 PptxGenJS chart 渲染的图表类型。
    // 每项必须属于：bar | bar3d | line | pie | doughnut |
    // radar | scatter | area。白名单之外的图表必须先栅格化为 PNG，
    // 然后以 image 元素嵌入，并把对应 card_id 列入下方 cards_rasterized_to_image。
    "chart_types_used": [],

    // spec 中将引用的字体列表。必须来自 PowerPoint 安全字体白名单
    // （见 {{PPTXGENJS_CHEATSHEET}}：Calibri / Cambria / Georgia /
    // Trebuchet MS / Arial / Garamond / Consolas / Courier New / ...）。
    // 即使 HTML 预览使用了 web 字体（Inter / Manrope / Geist /
    // Space Grotesk 等），spec 这里也禁止出现。
    "fonts_used": [],

    // 本页独立图片张数（照片 + 栅格化降级的图表）。不计入装饰 PNG。
    "image_count": 0,

    // 装饰被烘焙到背景 PNG 的卡片 card_id 列表。原因通常是 CSS 用了
    // backdrop-filter / 复杂 gradient / glass 等无法在原生 PptxGenJS
    // 表达的效果。这些卡片的文字仍走原生 text 元素（可编辑），仅装饰
    // 衬底锁定在背景图里。
    "card_baked_into_decoration": [],

    // 视觉过于复杂、必须栅格化为 PNG 并以 type: image 写入 spec 的
    // 卡片 card_id 列表。
    "cards_rasterized_to_image": []
  }
}
```

### 写出前自检（不通过则必须修页面计划再写）

遍历整页验证：

- 每张图表卡片的 `chart_type` 要么属于原生白名单，要么把它的 `card_id` 加入 `cards_rasterized_to_image`。
- 你打算使用的每个字体都在 `fonts_used` 中，并且都属于 PowerPoint 字体白名单。
- `image_count` 与「实际图片卡片数 + 栅格化降级数」一致。
- 依赖 `backdrop-filter` / glass / conic-gradient 的卡片都已声明在 `card_baked_into_decoration`。

任何一项不通过，就要修页面计划（换图表类型、换字体、调整效果位置），改完再写出。

### 变量补充

| 变量 | 用途 |
|---|---|
| `PPTXGENJS_CHEATSHEET` | `pptxgenjs-cheatsheet.md` 的绝对路径（必要时打开核对约束白名单） |
