# 论文工坊 · ThesisBench

**在论文交给导师、走上答辩台之前，按导师和评委的标准先挑一遍毛病。**

学位论文导学协同系统　·　2026 第九届传智杯全国大学生数智创新与 AI 应用大赛「AI 创新应用挑战赛」（技术应用赛 · 个人赛 · B 组）

- **当前实现**：`nicegui-lab/`（NiceGUI 4 · Python 3.10+ · SQLite，单页应用）
- **业务内核**：`core/`（纯 Python，无界面依赖，可独立测试）
- **演进历史**：v1.x Streamlit 版完整保留在 Git 提交历史中，当前仓库只保留 NiceGUI 正式实现

> 完整设计说明见 **[docs/技术文档.md](docs/技术文档.md)**（PDF：`docs/技术文档.pdf`）。

---

## 一、10 分钟极速复现

**环境要求**：Python 3.10 及以上（在 3.13 上验证）；Windows / macOS / Linux 均可。
不需要数据库服务、不需要 Node、不需要任何构建步骤。

### 1. 获取代码

```bash
git clone https://github.com/rain1ly/thesis-bench.git
cd thesis-bench
```

### 2. 创建虚拟环境并安装依赖

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r nicegui-lab/requirements.txt
```

依赖清单只有 4 个第三方包（其余为 Python 标准库）：

| 依赖 | 用途 |
|---|---|
| `nicegui>=4.2,<5` | 界面框架（单页、事件级刷新、内置 Web 服务） |
| `python-docx>=1.2` | 解析论文 docx（段落、标题、图表、版式统计） |
| `openai>=1.30` | 调用 OpenAI 兼容接口（DeepSeek / 智谱 / 通义等）；**懒加载**，不装也能跑全站 |
| `python-dotenv>=1.0` | 读取 `.env` 中的三行配置 |

### 3. 配置环境变量（可选）

```bash
# Windows（cmd）
copy .env.example .env
# macOS / Linux
cp .env.example .env
```

打开 `.env`，把 `OPENAI_API_KEY` 换成自己的密钥即可（默认 DeepSeek，可换任意 OpenAI 兼容接口）。

**不填也能跑**：无密钥时「AI 起草草稿」「AI 评委追问」两处自动降级，其余功能（四类检查、格式规则、FAQ、统计、预演台出题与判分等）全部可用 —— 全部是确定性计算，不调模型。

环境变量模板（`.env.example` 同款）：

```dotenv
OPENAI_API_KEY=在这里填你的密钥
OPENAI_BASE_URL=https://api.deepseek.com/v1
OPENAI_MODEL=deepseek-chat
```

| 变量 | 必填 | 说明 | 默认 |
|---|---|---|---|
| `OPENAI_API_KEY` | 否 | AI 密钥（`sk-` 开头）；留空则 AI 两处降级 | 空 |
| `OPENAI_BASE_URL` | 否 | OpenAI 兼容接口地址 | `https://api.deepseek.com/v1` |
| `OPENAI_MODEL` | 否 | 模型名 | `deepseek-chat` |
| `TB_PORT` | 否 | 服务端口 | `8600` |
| `TB_DATA` | 否 | 数据目录（`qa.db` / `rehearsal.db` / `notify.db` 所在目录） | 仓库根 `data/` |
| `TB_CORE` | 否 | `core/` 所在目录（隔离测试用） | `nicegui-lab/` 上一级（仓库根） |

### 4. 启动

```bash
cd nicegui-lab
python app.py
```

也可以 Windows 双击 `nicegui-lab/run.bat`（或根目录 `start-nicegui.bat`）。

打开浏览器访问 **http://localhost:8600**。

- **首次启动会自动载入示例数据**：34 条示例答疑（4 位虚构学生：陈/李/王/赵同学，2 位老师：张/刘老师），页面与设置区均标注「示例数据」。
- 数据库文件（`data/qa.db` 等）不入库，首次运行由代码自动生成，无需任何准备工作。

### 5. 五分钟走一遍完整链路

| 步骤 | 位置 | 操作 | 应看到什么 |
|---|---|---|---|
| 1 | 首页 | 看三段链条与 KPI 台账 | 当前身份（陈同学）的提问统计、待办数量 |
| 2 | 答疑台 ·「我要提问」 | 在问题框输入「参考文献怎么著录」 | 实时出现「知识库命中 1 条常见问题」+ 相近历史问题推荐 |
| 3 | 答疑台 ·「我要提问」 | 输入「图表编号从 1 开始还是从 0 开始？」→ 提交 | 提示已派给张老师、排在队列第 N 位 |
| 4 | 顶栏身份牌 → 张老师 | 点开右上铃铛 → 点进新问题 | 红点未读、通知面板可滑删/全部已读；问题可修改草稿、加标签、选模板、通过入库 |
| 5 | 老师端「班情」「在线时段」 | 看 KPI、本周答疑统计与分类分布；登记在线时段 | 统计横条图；学生端提问处同步显示老师在线/下一时段 |
| 6 | 学生端 → 写作台 | 上传 `data/samples/第三章 智能温室监控系统的感知层设计与数据预处理.docx` | 四类确定性检查清单（文献引用 / 图表悬空 / 章节结构 / 标题承诺） |
| 7 | 写作台（学生） | 上传第二条样章 → 看「修改轨迹」 | 本次对比：解决了哪些、新引入了哪些、仍存在哪些 |
| 8 | 写作台（张老师） | 「格式规则」上传 `data/samples/XX学院本科毕业论文模板示例.docx` → 保存并启用 → 学生再传论文 | 预览读出 6 项规则；检查结果出现格式项并标注依据规范 |
| 9 | 学生端 → 预演台 | 生成题单 → 作答第 1 题 → 提交 | 只报要点覆盖（如 1/3、3/3）不打分；逐题轨迹；可点「让 AI 评委追问」 |
| 10 | 「05 设置」 | 数据来源与清空 / 环境自检 | 示例数据一键清空（需确认）；密钥四态诊断与连通性测试 |

> 想看视频演示的逐镜操作与预演台标准答案，见《视频演示分镜表.docx》与《演示问题与回答.txt》（均由 `scripts/` 下脚本生成 / 随提交提供）。

---

## 二、运行测试

```bash
python -m pytest -q
```

预期输出：**141 passed**（约 9 秒）。全部测试使用临时数据库，不触碰演示数据。

测试分层：规则检查 / 格式规则 / 答疑存储 / 身份可见性 / 启动自愈 / 预演判分 / 批量标签 / 快捷模板 / FAQ / 统计 / 进度看板 / 在线时段 / 版本管理 —— 13 个测试文件，条数见 `docs/技术文档.md` 第 6.1 节。

---

## 三、目录结构

```
core/                       业务内核（纯 Python，不依赖界面，可独立测试）
  schemas.py                数据模型：DocProfile / Paragraph / Section / Issue
  parser.py                 docx → 章节树 + 段落 + 图表统计 + 版式统计
  checker.py                四类规则检查 + 按格式规范比对（确定性，不调模型）
  format_rules.py           从 Word 模板解析格式规则 + 规则校验
  qa_store.py               答疑/学生/模板/FAQ/在线时段/版本/格式规范 SQLite 存储
  qa_seed.py                34 条示例答疑（4 位虚构学生，其中 4 条来自公开社区已脱敏）
  identity.py               身份可见性与待办路由（纯函数）
  rehearsal.py              风险画像 / 题库 / 出题 / 要点覆盖判分（确定性）
  rehearsal_store.py        预演作答记录存储
  bootstrap.py              启动自愈：空库自动载入示例、清空防回灌
  ai_client.py              模型封装（唯一允许出现 API 调用的地方）

nicegui-lab/                界面层（NiceGUI 版，正式实现）
  app.py                    页面装配与入口（默认端口 8600）
  tb/                       页面模块：home / qa / writing / rehearsal / shell / kit
                            notify_bell / notify_store / memo / checklist / state
  theme.css                 纸墨视觉：设计 token 与全部样式
  *.js                      原生移植的前端交互：fx / techtext / glideselect /
                            ghostfibers / swipe-row / memo-widget / widescreen
  requirements.txt          Python 依赖清单

scripts/                    运维与材料脚本（不参与运行）
  reset_demo.py             把示例数据复位到干净状态（--yes 才执行）
  make_techdoc_pdf.py       docs/技术文档.md → PDF（≤30 页校验）
  make_intro_docx_ng.py     《作品介绍》生成器
  make_requirements_docx.py 《需求分析与功能实现清单》生成器
  make_storyboard_docx.py   《视频演示分镜表》生成器
  prompt_demo.py            Prompt 约束对比演示

docs/                       技术文档（md + pdf）/ AI 协作说明 / 真实提问候选清单
prompts/                    系统内置 Prompt 归档与约束来历
tests/                      141 条回归测试
data/samples/              两份真实样章 + 一份示例格式模板（上传演示用）
data/*.db                  SQLite 数据文件（不入库；首次启动自动生成）
```

---

## 四、功能一览（30 项）

**学生端（15）**：我要提问、提问前自动比对（FAQ / 沉淀库 / 查重）、FAQ 知识库、我的问题（导出 Markdown）、公开问答、答疑排队位置、消息中心、悬浮便签（转清单）、论文上传四类检查、格式规范检查、论文进度看板、论文版本管理（修改轨迹）、风险画像与预演题单、作答与要点覆盖、AI 评委追问。

**老师端（10）**：待办审核（核对门禁）、多维筛选与标签分类、批量回复、快捷回复模板（内置 4 条 + 私有）、班情仪表盘、答疑统计（本周数量 + 分类分布）、在线时段设置、我的学生 / 沉淀库、老师收件箱、格式规则自定义（上传本校 Word 模板）。

**公共 / 系统（5）**：多身份切换（6 个演示身份，切身份即切数据视图）、示例数据与清空、环境自检（含低配模式）、宽屏等比放大（以网页全屏帧为基准，宽高双约束）、纸墨视觉与交互细节。

其中 11 项为 12 月按第二轮需求新增的功能（模板、FAQ、进度、统计、批量与标签、在线时段与排队、版本管理、格式规则）。

---

## 五、设计边界（三句话）

1. **数据是示例数据**：34 条示例答疑，4 位虚构学生，其中 4 条问题取自公开社区记录并已脱敏；页面与文档均明确标注。
2. **要点覆盖是保守下限**：关键词匹配，换种说法可能漏判；界面固定写明「自查清单，非成绩单，导师可人工修正」。
3. **AI 只起草、不裁决**：模型的产出永远是「待审核」草稿或「仅供参考」的追问；规则能判的（引用、结构、要点覆盖、出题）全部用确定性纯函数。

---

## 六、数据复位与隔离实例

```bash
# 1. 复位到干净示例数据（会先备份 .bak，再重写 34 条、陈同学 15 条；清空预演记录）
python scripts/reset_demo.py          # 只看状态
python scripts/reset_demo.py --yes    # 真的重置

# 2. 用隔离数据目录启动（不污染演示库）
# Windows
set TB_DATA=.\my-data && set TB_PORT=8602 && python nicegui-lab\app.py
# macOS / Linux
TB_DATA=./my-data TB_PORT=8602 python nicegui-lab/app.py
```

---

## 七、常见问题

| 现象 | 原因 / 处理 |
|---|---|
| 端口 8600 被占用 | 设 `TB_PORT=8601` 再启动；或关闭已运行的服务窗口 |
| `ModuleNotFoundError: nicegui` | 没在虚拟环境里装依赖：确认 `pip install -r nicegui-lab/requirements.txt` 用的是同一个 Python |
| AI 按钮点了没反应 / 提示未配置 | 没有 `.env` 或 `OPENAI_API_KEY` 还是模板原文；到「05 设置 → 环境自检」看诊断。不配也能跑完全流程 |
| 想重新看到示例数据 | 「05 设置 → 数据来源与清空」清空后不会自动回来；学生端「我的问题」空态有「载入示例数据」按钮，或运行 `scripts/reset_demo.py --yes` |
| 页面样式没更新 | `theme.css` / `*.js` 在启动时读入内存，修改后需重启 `app.py` |

---

## 八、材料索引

| 材料 | 位置 |
|---|---|
| 技术文档（Markdown / PDF） | `docs/技术文档.md` / `docs/技术文档.pdf` |
| AI 协作说明 | `docs/AI协作说明.md` |
| AI 对话快照 / 协作过程记录 | `docs/AI协作过程记录.md`、`docs/ai-snapshots/`（成品 docx：`素材-ng/AI协作过程记录.docx`） |
| 视频演示分镜表 | 桌面 / 工作区《视频演示分镜表.docx》（`scripts/make_storyboard_docx.py` 生成） |
| 需求分析与功能实现清单 | `scripts/make_requirements_docx.py` 生成的 docx（工作区 `素材-ng/`） |
| 作品介绍 | `scripts/make_intro_docx_ng.py` 生成的 docx（工作区 `素材-ng/`） |
| 部署与运行 | 本 README 第一节（10 分钟复现）与第七节常见问题 |
| 系统内置 Prompt | `prompts/`（起草 / 追问 / 约束来历） |
