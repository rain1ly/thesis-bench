# nicegui-lab ｜论文工坊 NiceGUI 实现

仓库的正式界面层。完整的环境配置、10 分钟复现步骤、功能说明见 **[根目录 README.md](../README.md)**。

## 跑法

```bash
cd nicegui-lab
pip install -r requirements.txt
python app.py          # 打开 http://localhost:8600
```

## 模块地图

| 文件 | 职责 |
|---|---|
| `app.py` | 页面装配与入口；`@ui.refreshable` 各区块；身份切换整页刷新 |
| `tb/home.py` | 首页：字标、三段链条、KPI 台账 |
| `tb/qa.py` | 答疑台：学生提问 / 我的问题 / 公开问答；老师待办 / 班情 / 我的学生 / 沉淀库 / 在线时段 |
| `tb/writing.py` | 写作台：上传检查、论文进度看板、修改轨迹、老师端格式规则 |
| `tb/rehearsal.py` | 预演台：风险画像、题单、作答判分、逐题轨迹、AI 评委追问、清单补充项 |
| `tb/notify_bell.py` / `notify_store.py` | 顶栏消息铃铛与收件箱（独立 `notify.db`，3 秒轮询） |
| `tb/memo.py` / `checklist.py` | 悬浮便签与答辩准备清单 |
| `tb/shell.py` / `kit.py` / `state.py` | 顶栏与侧栏、控件封装、页面级状态 |
| `theme.css` | 纸墨视觉的全部样式 |
| `*.js` | 前端交互（原生移植，无外部依赖）：fx / techtext / glideselect / ghostfibers / swipe-row / memo-widget / widescreen |

## 可选环境变量

| 变量 | 作用 | 默认 |
|---|---|---|
| `TB_PORT` | 服务端口 | `8600` |
| `TB_DATA` | 数据目录（写测试用，避免污染 `data/`） | 仓库根 `data/` |
| `TB_CORE` | `core/` 所在目录 | 上一级（仓库根） |
