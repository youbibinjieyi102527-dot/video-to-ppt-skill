---
name: video-to-ppt
description: >-
  Extract intuitive explanations, analogies, whiteboard sketches, and code walkthroughs from
  educational videos (e.g., Bilibili or YouTube URLs), redraw clean 300 DPI hand-drawn chalkboard
  diagrams or annotated code cards, and build or update a concise, de-AI'd presentation via
  ppt-master alongside a figure-by-figure speech script and Q&A crib sheet. Use when the user
  provides a video link to improve or create a PPT, asks to extract and adapt video diagrams into
  slides, or wants to combine a research paper with a video explanation into an academic deck.
---

# Video-to-PPT（视频图解提炼 + `ppt-master` 联动工作流）

本 Skill 用于把优质讲解视频（如 B 站、YouTube 等）中的**通俗类比、手绘板书、具体数字算例和代码讲解**转化为高清、无遮挡、风格统一的 PPT 配图，并联动全局 **`ppt-master`** Skill 完成原生可编辑 `.pptx` 导出、质检交付与上台演讲稿配套产出。

> **联动原则**：排版规范、SVG 编写、质检门禁与原生 PPTX 导出推荐读取并严格遵循已安装的 **`ppt-master`** Skill（如 `../ppt-master/SKILL.md`；若当前环境未安装 `ppt-master`，可回退为直接调用 `python-pptx` 拼装本 Skill 生成的 300 DPI 配图）。本 Skill 专注上游视频拆解与缓存、画面分流与模板化重绘、自动防重叠校验、符号对齐、防返工确认与下游安全交付及演讲稿配套。

---

## 一、双模式选择（先定模式，再动手）

收到任务后，根据用户素材先确定运行模式（若未明说，默认按素材自动判定并在 Step 3 确认）：

| 模式 | 适用场景 | 结构与记号规则 | 来源与水印策略 |
| :--- | :--- | :--- | :--- |
| **模式 A：论文 + 视频双源模式**（学术组会默认） | 用户同时提供论文 PDF / 已有 PPT 与辅助讲解视频 | 以论文严谨主线为准（推荐 **WHY / WHAT / HOW** + 独立章节转场页）；**数学符号统一按原论文记号**（如论文用 `r`，则自动替换掉视频里的别名 `k`），保留论文原图与核心实验表，在概念难点页嵌入黑板直觉图 | 默认**不在正文图内或页脚保留视频来源/UP 主水印**（仅在用户明确要求时保留） |
| **模式 B：纯视频科普转 PPT 模式** | 用户仅提供一个或多个讲解视频，无配套论文 | 直接按视频章节与叙事节奏拆页，完整保留视频的生活类比、逐步推导与核心金句 | 可按需在封面或尾页注明参考视频出处 |

---

## 二、标准六步执行流程

### Step 1：字幕优先提取 + `video_notes.md` 缓存与时间戳溯源
先复用缓存、优先拉取字幕与自动抽帧，再按需用 `browser` subagent 补齐板书细节，避免低效人工拖进度条反复看视频：

1. **先查缓存，再跑四级提取瀑布流**：运行 [extract_video_context.py](./scripts/extract_video_context.py)（支持在线 URL、本地字幕 `--from-subtitle` 或本地视频 `--from-video`）：
   - **Tier 0（来源校验缓存复用）**：若项目目录已有同源 `video_notes.md`（核对 `SOURCE_KEY` 一致且未传 `--force`），直接命中缓存复用；若换了新视频则自动备份旧笔记为 `video_notes.prev.md` 并清理过期媒体缓存后刷新；
   - **Tier 1（字幕优先）**：检测到 `yt-dlp` 时自动拉取标题、章节分段与 CC / AI 字幕（优先中文、次选英文，支持 YouTube 双行滚动 VTT 后缀-前缀去重），输出带 `[MM:SS]` 时间戳的 `video_cache/transcript.txt`；
   - **Tier 2（语音转写兜底）**：若无字幕且已安装 `faster-whisper`，可加 `--asr` 自动语音转写；
   - **Tier 3（场景切换 + 静态板书兜底抽帧）**：加 `--keyframes` 且已安装 `ffmpeg` 时，先按 `select='gt(scene,0.30)'` 抽帧，若为固定机位手写板书导致帧数 `< 3`，自动回退为按章节或等间隔抽帧并命名为 `video_cache/keyframes/kf_MMmSSs.png`，直接用 `read_file` 看图；
   - **Tier 4（`browser` subagent 兜底）**：若未安装 `yt-dlp`/`ffmpeg` 或需要补充画面板书细节，脚本会先初始化 `video_notes.md` 骨架并输出 `STATUS=PENDING_BROWSER_FALLBACK`，此时委派 `browser` subagent 打开视频页（优先查看页内 CC/AI 字幕与章节看点，再按关键时间点截图读屏）。
2. **沉淀并维护 `video_notes.md`**（标准模板见 [video-notes-template.md](./references/video-notes-template.md)）：
   - 将提取到的**通俗类比、手绘板书与数字算例、核心代码讲解、核心金句**按分类写入 `video_notes.md`，**每条必须保留 `[MM:SS]` 时间戳**；
   - 后续每页 PPT 与每张重绘配图都在 `video_notes.md` 末尾的溯源表中记录对应的来源时间点，方便重跑或会前复核。
3. **合规红线**：如 `yt-dlp` 返回 `STATUS=BLOCKED_AUTH_OR_CAPTCHA` 或浏览器遇到登录墙、付费墙、验证码，立即停止并如实报告用户，绝不绕过。
4. 若处于**模式 A**，并行阅读论文 PDF，提取关键公式、实验数据表及可直接高清裁切的论文原图（300 DPI）。

---

### Step 2：画面分流与模板化重绘决策（绝不粗糙糊截图）
对采集到的全部视觉素材按画面类型做三路分流（详细视觉规范见 [visual-guidelines.md](./references/visual-guidelines.md)）：

| 画面类型 | 处理方式 | 工具 / 模板（[chalkboard_helpers.py](./scripts/chalkboard_helpers.py)） |
| :--- | :--- | :--- |
| **手绘板书 / 概念类比 / 公式与矩阵推导** | 去人物遮挡、去弹幕水印，按所选视觉主题（默认深墨蓝黑板 `sketch-chalk`，或一键切 `whiteboard` / `academic-blue` / `dark-tech` / `--from-pptx-theme` 跟随用户模板取色）高清重绘（300 DPI，中文注释用楷体 `HAND_FONT`，数字用微软雅黑 `NUM_FONT`） | 优先调用声明式模板或 `--spec <json> --theme <主题>`：`draw_equation_breakdown`（公式下大括号拆解）、`draw_analogy_pair`（左类比↔右技术）、`draw_step_flow`（多步推导）、`draw_before_after`（新旧方案对比）、`draw_matrix_demo` / `draw_matrix`（任意 N×M 矩阵）；复杂自由板书再组合原语 `draw_chalk_board` / `hand_text` / `hand_box` / `hand_oval` / `hand_brace_under` |
| **核心代码片段讲解** | 拒绝模糊 IDE 黑底截图；采用 `Pygments` 词元级语法高亮 + 右侧行对齐连线批注卡，将关键代码行直接连向公式/架构概念 | `draw_annotated_code_card`（或 `--spec` 模板 `"annotated_code"`，支持任意语言 `language="python"`） |
| **论文原图 / 真实实验图 / 清晰产品界面** | 从 PDF 300 DPI 无损裁切或保留原图，装裱进统一圆角卡片，不瞎重绘 | `pymupdf` 裁切 + `ppt-master` 卡片框 |

---

### Step 3：防返工确认门禁（10 秒确认大纲与插图清单）
在批量生成整套 SVG 之前，先向用户呈现一份**精简确认清单**（除非用户明确指示“直接一步做到完，不用确认”）：
1. **选定模式与整体框架**（如模式 A，WHY / WHAT / HOW + 独立章节转场页，共 X 页）；
2. **PPT 模板与配图主题**（可选 `ppt-master` 任意风格或直接填充用户原生 `.pptx`/`.potx` 模板；配图同步选 `sketch-chalk` / `whiteboard` / `academic-blue` / `dark-tech`，或 `--from-pptx-theme <模板.pptx>` 自动吸色 + `--transparent` 透明外底）；
3. **插图分流与模板清单**（明确哪几页用哪个模板或代码批注卡、来源视频 `[MM:SS]`、哪几页保留论文原图）；
4. **符号与出处约定**（如统一按论文记号 `r`，是否隐藏视频出处标签）。

确认后再进入 Step 4，避免全片画完后大面积返工。

---

### Step 4：按占位框精确出图、自动查重叠 + 逐张目视核验
1. **精确占位框比例**：调用 [chalkboard_helpers.py](./scripts/chalkboard_helpers.py)（或 `--spec <fig.json> --strict-layout`）生成所有 300 DPI PNG 到 `ppt-master` 项目的 `images/` 目录时，**务必传入 SVG `<image>` 占位框的 `slot_size=(W, H)`**（或先用 `figsize_from_slot(W, H)` 换算），确保导出 PNG 宽高比与占位框精确一致（`crop=no-crop`）。
2. **自动布局碰撞门禁**：所有模板与代码卡默认执行 `check_overlaps(fig, ax)`，基于真实渲染边界框检测**文字重叠、箭头穿字、文字溢出自身卡片/胶囊边界、卡片越界裁切**；建议传 `strict_layout=True` / `--strict-layout` 将其设为硬门禁，有碰撞直接报错修正。
3. **硬性目视检查**：通过自动碰撞检测后，仍须使用 `read_file` 查看**每一张**新生成的 PNG，确认：
   - 视觉留白均衡、楷体注释与公式层次清晰、无缺字方块（□）；
   - 符号完全统一（如模式 A 下零视频别名、零多余出处标签）。
4. 发现任何视觉瑕疵当场修正并重新 `read_file` 复验，同时将每张图对应的视频时间点 `[MM:SS]` 回填到 `video_notes.md` 的溯源表。

---

### Step 5：联动 `ppt-master` 排版、少字去 AI 味与串行导出
1. 读取环境中已安装的 `ppt-master` Skill（`../ppt-master/SKILL.md`）并严格遵守其流程（默认推荐 `sketch-notes` 暖纸底 `#FAF9F6` 配 `sketch-chalk` 黑板插图；若用户指定其他风格或提供学校/课题组原生 `.pptx` 模板，则走 `ppt-master` 对应生成或原生模板填充路线，配图切换对应 `theme` 或 `--from-pptx-theme` + `--transparent`）。若当前环境未安装 `ppt-master`，可直接用 `python-pptx` 创建 16:9 演示文稿并按占位框插入 300 DPI PNG 与原生表格。
2. **少字多图与去 AI 味硬性约束**（详表见 [visual-guidelines.md](./references/visual-guidelines.md)）：
   - 纯视觉讲解页正文控制在 **≤ 180 字**，含原生数据表页控制在 **≤ 420 字**；
   - 正文与演讲者备注严禁出现 AI 味套话（如 `闭环、痛点、核心鸿沟、赋能、抓手、范式、反直觉、震撼、值得注意的是` 等）。
3. 跑通 `ppt-master` 质量门禁与**严格串行 Step 7**（每条命令单独执行）：
   - `project_manager.py validate <PROJ>`
   - `stamp_native_fallbacks.py <PROJ>/svg_output --write`
   - `svg_quality_checker.py <PROJ> --canonical-authoring --stage final --json`（必须 **0 errors, 0 warnings**）
   - 串行执行：`total_md_split.py` → `finalize_svg.py` → `svg_to_pptx.py <PROJ> --native-charts-and-tables`
4. 用 Edge 无头模式渲染全部新增/改动页面，通过 `read_file` 做最终整页视觉巡检。

---

### Step 6：安全交付（默认硬拦截 + Windows 文件锁防呆）+ 配套演讲稿与 Q&A 产出
1. 运行 [safe_deliver_pptx.py](./scripts/safe_deliver_pptx.py) 一次性完成：
   - **OOXML 结构校验**（传 `--validate-ooxml` 自动调用 `pptx/scripts/office/validate.py`）；
   - **成品去 AI 味、禁用词默认硬拦截与对齐字数审计**：递归遍历组合图形、原生表格与备注，**默认开启严格拦截（0 命中才放行；学科正式术语如 `冷启动/锚点/范式` 可用 `--allow` 放行，单字母 `--ban k` 自动按词边界匹配不误杀 `rank/token`；草稿调试可用 `--no-strict`）**，并同步按 **纯图页 ≤ 180 字**（`--max-visual-chars 180`）和 **表格页 ≤ 420 字**（`--max-table-chars 420`）逐页核验；
   - **Windows 文件锁 & WPS 锁文件防呆 + 原子写入**：同路径交付自动跳过覆盖避免 `SameFileError`；若目标 `.pptx` 存在 `~$`/`.~` 锁文件或被 PowerPoint / WPS 占用，自动保留原文件并安全另存为递增版本（如 `*_v2.pptx`），否则经临时文件原子替换并核对 SHA-256。
2. 同步产出配套 **`<PPT名>_演讲稿与QA.md`**（严格参考 [script-and-qa-template.md](./references/script-and-qa-template.md)）：
   - 逐页口播正文 + 建议时长 + 来源视频时间点 `[MM:SS]`；
   - **“一图一讲”**：每张图/表必须包含【坐标与符号白话翻译】+【激光笔指向顺序】+【30 秒顺口话术】；
   - **组会 Q&A 速查**：同时配备 **基础概念 Q&A**（防跨方向/低年级同学提问）与 **深度追问 Q&A**（防导师/审稿视角挑刺）。
3. 将全部高清配图同步到工作区 `assets/figures/`，保留 `video_notes.md` 便于后续增量更新，并向用户提供可点击的文件链接与质检摘要。
