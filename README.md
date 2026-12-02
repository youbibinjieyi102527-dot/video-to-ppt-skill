# video-to-ppt

> **将优质讲解视频（B 站 / YouTube）与学术论文一键转化为高颜值、去 AI 味、原生可编辑的学术/科普 PPT，并配套逐图演讲稿与两档 Q&A 速答。**
>
> An **Agent Skill (`SKILL.md`)** that extracts intuitive analogies, whiteboard sketches, toy examples, and code walkthroughs from educational videos, redraws clean 300 DPI diagrams & syntax-highlighted code cards, and delivers an editable `.pptx` + figure-by-figure speech script and Q&A crib sheet.

---

## 效果预览（Showcase）

以下 12 页《*Attention Is All You Need*》高校蓝白学术版（`academic-blue` 主题）由本 Skill 结合原论文 PDF 与 B 站动画视频端到端生成，全部原生可编辑矢量形状 + 2 张 PowerPoint 原生表格 + 7 张 300 DPI 定制配图 + 0 命中 AI 套话：

| Slides 01–06 | Slides 07–12 |
| :---: | :---: |
| ![Slides 01-06](assets/preview_slides_01_06.png) | ![Slides 07-12](assets/preview_slides_07_12.png) |

---

## 核心特性

- **双模式工作流**
  - **模式 A（论文 + 视频双源）**：以论文主线（WHY / WHAT / HOW）与论文数学符号为准，自动修正视频符号别名、去除 UP 主水印，把视频直觉融入学术组会汇报。
  - **模式 B（纯视频科普转 PPT）**：按视频章节节奏拆页，完整保留通俗类比与数字算例。
- **四级视频提取瀑布流**（`scripts/extract_video_context.py`）
  - 来源校验缓存复用 → `yt-dlp` 字幕与章节拉取（含滚动 VTT 去重） → `faster-whisper` 本地语音转写 → `ffmpeg` 场景切换与静态板书兜底抽帧 → 浏览器子代理兜底。
- **300 DPI 模板化重绘 + 自动防重叠门禁**（`scripts/chalkboard_helpers.py`）
  - 内置 6 种声明式图解模板（公式大括号拆解、左右类比映射、多步推导流、新旧方案对比、任意 N×M 矩阵、`Pygments` 词元级语法高亮代码批注卡）。
  - 支持 4 套内置配色主题（`sketch-chalk` / `whiteboard` / `academic-blue` / `dark-tech`）以及 `--from-pptx-theme <模板.pptx>` 自动提取学校/课题组模板配色 + `--transparent` 透明底导出。
  - 自动检测文字重叠、箭头穿字、卡片溢出与画布裁切（`--strict-layout`）。
- **严苛质检与安全交付**（`scripts/safe_deliver_pptx.py`）
  - 递归审计 GroupShape、原生表格与演讲者备注：强制执行单页字数红线（视觉页 ≤ 180 字、表格页 ≤ 420 字）、17 项 AI 套话 0 命中阻断、词边界禁用词扫描、可选 OOXML 结构校验、Office/WPS 锁文件保护与原子覆盖 + SHA-256 校验。
- **配套上台演讲稿与两档 Q&A**
  - 自动产出 `<PPT名>_演讲稿与QA.md`，覆盖每张图的白话符号翻译、激光笔指向顺序、A 档基础概念速答与 B 档深度追问。

---

## 快速安装

### 1. 安装 Python 依赖

```bash
pip install -r requirements.txt
# 如需直接抓取在线视频字幕/音频，可选安装：
# pip install yt-dlp faster-whisper
```

### 2. 导入到你使用的 AI Agent 客户端

#### DeepSeek Harness (`dsh`) / 通用 Agent Skills 客户端

```bash
git clone https://github.com/youbibinjieyi102527-dot/video-to-ppt-skill.git ~/.agents/skills/video-to-ppt
```

#### Antigravity

```bash
git clone https://github.com/youbibinjieyi102527-dot/video-to-ppt-skill.git ~/.gemini/config/skills/video-to-ppt
```

#### Claude Code

```bash
git clone https://github.com/youbibinjieyi102527-dot/video-to-ppt-skill.git ~/.claude/skills/video-to-ppt
```

#### 豆包电脑版（工作任务模式）/ 扣子（Coze）

1. 前往 [Releases](https://github.com/youbibinjieyi102527-dot/video-to-ppt-skill/releases) 下载打包好的 `video-to-ppt.zip`；
2. 在豆包电脑版切至「工作任务」→「技能 / 我的技能」→「上传技能」，直接拖入 `.zip` 即可导入。

> **可选增强**：本 Skill 推荐与 `ppt-master` Skill（负责 SVG → 原生 DrawingML PPTX 导出）搭配使用；若当前环境未安装 `ppt-master`，Agent 会自动回退为使用 `python-pptx` 拼装 300 DPI 配图与表格。

---

## 使用示例

在支持 Agent Skills 的对话中直接发指令即可触发：

- **论文 + 视频双源模式（学术组会）**：
  > 「结合我上传的论文 PDF 和这个 B 站讲解视频 `<URL>`，用 `academic-blue` 主题帮我做一份 12 页组会 PPT 和配套演讲稿。」
- **纯视频科普模式**：
  > 「把这个视频 `<URL>` 整理成一份黑板手绘风格的科普 PPT，并输出逐图演讲稿。」
- **单独调用绘图引擎（CLI）**：
  ```bash
  # 查看所有内置主题与模板
  python scripts/chalkboard_helpers.py --list-themes
  python scripts/chalkboard_helpers.py --list-templates

  # 运行内置自检，生成 6 张示例图
  python scripts/chalkboard_helpers.py --selftest ./selftest_out --theme academic-blue --strict-layout
  ```

---

## 目录结构

```text
video-to-ppt-skill/
├── SKILL.md                          # Agent Skill 主指令与六步工作流
├── README.md
├── LICENSE                           # MIT License
├── requirements.txt
├── scripts/
│   ├── chalkboard_helpers.py         # 300 DPI 图解与代码卡引擎 + 4 套主题 + 防重叠检测
│   ├── extract_video_context.py      # 四级视频/字幕/关键帧提取瀑布流
│   └── safe_deliver_pptx.py          # 字数红线 + 去 AI 味 + OOXML 校验 + 原子交付
├── references/
│   ├── visual-guidelines.md          # 视觉排版、色彩搭配与去 AI 套话规范
│   ├── video-notes-template.md       # 视频笔记与时间戳溯源缓存模板
│   └── script-and-qa-template.md     # 逐图演讲稿与两档 Q&A 模板
└── assets/                           # README 效果预览图
```

---

## License

[MIT License](LICENSE) © 2026 youbibinjieyi102527-dot
