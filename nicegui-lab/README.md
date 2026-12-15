# 论文工坊 · ThesisBench ｜ NiceGUI 版（转正）

这是**正式实现**，不是实验分支：Streamlit 版的全部功能已经迁到这里，
业务逻辑仍在 `core/`（主程序仓库），一行没有重写。

- 主程序（Streamlit）：`C:\Users\rei\Desktop\work`，**零改动**，仍可运行
- 这一版：`nicegui-lab/`，读同一个 `data/qa.db`，端口 8600

---

## 跑法

双击 `run.bat`，或：

```bat
cd C:\Users\rei\WorkBuddy\2026-10-24-13-03-59\nicegui-lab
..\.venv-nicegui\Scripts\python.exe app.py
```

打开 http://localhost:8600

两个可选环境变量（都只影响这一版）：

| 变量 | 作用 |
|---|---|
| `TB_PORT` | 换端口。默认 8600 |
| `TB_DATA` | 换数据目录（`qa.db` / `rehearsal.db`）。**写入测试必须用它**，否则会把演示库的 34 条改成 35 条 |
| `TB_CORE` | 指向另一个主程序仓库副本，默认 `C:\Users\rei\Desktop\work` |

例：`set TB_DATA=.\testdata && set TB_PORT=8601 && ..\.venv-nicegui\Scripts\python.exe app.py`

---

## 功能对照（Streamlit → NiceGUI）

| 功能 | 状态 | 落点 |
|---|---|---|
| 首页：三层卡片 / 闭环链条 / COVERAGE 圆环 / 待办队列 / 页脚统计 | ✅ | `tb/home.py` |
| 身份切换（学生 / 老师，按名字） | ✅ | `tb/shell.py` + `tb/state.py` |
| 学生：修改论文题目与指导老师 | ✅ | `tb/qa.py::_student` |
| 学生：提问（阶段 / 分类 / 可见性 / 交给谁） | ✅ | `_ask_form` |
| 提问查重（只查自己问过的） | ✅ | `_ask_form` 的输入监听 |
| AI 起草（流式，失败可降级为人工） | ✅ | `kit.stream_into` + `ai_client.chat_stream` |
| 学生：我的问题 / 公开问答 | ✅ | `_my_records` / `_open_pool` |
| 老师：待办（点名优先、隐私优先） | ✅ | `_todo` |
| 老师：审核入库（核对门禁 + 退回重问） | ✅ | `_todo` |
| 老师：我的学生 + 单生明细 | ✅ | `_students` |
| 老师：沉淀库（分类分布 + 已通过问答） | ✅ | `_archive` |
| 写作台：**上传即检查**（真实文档、真实结果）/ 四类检查 / 章节字数 / 章节明细 | ✅ | `tb/writing.py` |
| 预演台：风险画像 / 出题 / 作答判分 / 预演记录 / 逐题轨迹 | ✅ | `tb/rehearsal.py` |
| 预演台：AI 评委追问（提交后可用） | ✅ | `rehearsal.py` 的 `ask_ai` |
| 数据来源标记（**顶栏 chip**，悬停看详情）+ 清空示例（弹窗二次确认） | ✅ | `tb/shell.py` |
| 环境自检（密钥四态 + 8 token 连通性探测） | ✅ | `tb/shell.py` |
| 纸底黑框设计系统 | ✅ | `theme.css` |
| 特效：四角准星 / 磁吸 / 数字滚动 / 点击火花 / 滚动入场 | ✅ | `fx.js`（不再需要 iframe 越权） |
| 导航：**LineSidebar 竖排**（距离衰减标尺 + 滚动联动红线，窄屏退回顶栏） | ✅ | `tb/shell.py` + `fx.js::mountNav` |

---

## 验收记录（2026-12-12 18:00，跑在隔离库上，演示库未被触碰）

一次性跑完整条链路，全部在 `TB_DATA` 隔离的副本库上做写入，跑完删库；演示库核对仍是
`34 条 / 陈同学 15 条 / 待审核 4 条`，`rehearsal 0 条`，主程序 `git status` 干净。

| 环节 | 实测 |
|---|---|
| 首屏 | 竖栏 5 项（尺子 12 根短刻度）、`__TB_FX__.bound=7`、示例数据 chip 在顶栏 |
| 身份切换 | `学生 · 陈同学` → `老师 · 张老师`，弹层只有一个「确认切换」（曾经出现过两个） |
| 教师端页签 | 待办 / 我的学生 / 沉淀库 / 出题与作答 / 预演记录 |
| 待办排序 | 3 条：点名在前、隐私优先 |
| 审核门禁 | 未核对点入库 → `先点「我已核对这条答复」再入库`；核对后 → `#35 已通过，答复已入库` |
| 落库 | `qa`：`status=已通过`、`answer` 有正文、`reviewed_at` 有值 |
| AI 起草 | 逐字可见 `0→19→70→133` 字，草稿 180 字入库；提交后回显「刚生成的草稿：…」 |
| 写作台 | 上传真实 docx → `3,369 字 / 6 章 / 0 图 / 检出 6 项（3 严重）`，清单是这份文档自己的问题 |
| 写作台文件名 | 页脚显示真实文件名（修过 `<io.BytesIO object>`） |
| 预演台 | 出题 6 道 → 作答 → `已记录：1/3 · 有缺口`，`最近一次` 与「漏掉的要点」同屏 |
| 预演落库 | `rehearsal` 新增 1 条：`命中 2/3`、`level=基本`、`missing` 有值 |
| 环境自检 | 密钥四态读到 `.env`；8 token 探测真实回话 |
| 清空入口 | 弹窗二次确认；点「取消」后条数不变 |
| 控制台 | 零 `pageerror`、零 console error |

## 导航：LineSidebar（按组件源码实现，并按手绘稿改成「一把尺子」）

基础行为照组件源码：`nav > ul > li`，标尺线在**左侧**（用负的 `left` 放进 nav 的左内边距槽），
所有随动只写 `--effect`（0→1），由 CSS 的 `color-mix` / `scaleX` / `translateX` 表现。

在此之上按手绘稿加了一件事：**短刻度从「每格 1 根」变成「每格 3 根」，整列连起来看就是一把尺子。**

| prop | 组件默认 | 这里 | 说明 |
|---|---|---|---|
| `proximityRadius` | 100 | **130** | 行距从 42px 拉到 82px，100 时相邻项只有 0.09（等于不响应） |
| `maxShift` | 30 | 30 | 满 proximity 时标签右移量 |
| `falloff` | smooth | smooth | `p²(3−2p)` |
| `markerLength` | 60 | **64** | 长刻度；`scaleX(0.7 + effect×0.35)`，静息 45px / 悬停 67px |
| `markerGap` | 0 | **46**（`--arc-room`） | 长刻度与标签的间距，让出来给弧往右推 |
| `tickScale` | 0.5 | **0.4 / 0.56** | 小刻度 = 64 × 0.4 = **26px**，大刻度 = 64 × 0.56 = **36px** |
| `itemGap` | 20 | **60** | 行距；间隔 82px 才放得下 3 根短刻度 |
| `fontSize` | 1.1rem | 1.1rem | 编号 `0.85em`，与名称间距 `1rem` |
| `smoothing` | 100ms | 100ms | 逐帧指数趋近（不是 CSS transition） |
| `defaultActive` | null | 滚动联动 | 单页没有「打开即选中」，改用锚点位置判定 |
| 颜色 | 绿/灰/深灰 | 红 `#E30613` / 墨 `#111` / 灰 `#9A9A9A` | `color-mix(in srgb, accent calc(effect×100%), base)` |

**尺子怎么画**：短刻度铺满整根竖栏（一整页），沿一条**鼓向右侧的曲线**排列，
最突点固定在「03 写作台」。刻度本身保持**水平**（`TICK_TILT = 0`）——
早期试过按弧的斜率把刻度转成「垂直于尺边」，更像被压弯的钢尺，但用户口径要水平，
所以这套倾角机制留着、默认关掉：把 `TICK_TILT` 调到 0.8 就恢复。

为什么不能用渐变：弧要求每根刻度的水平起点各不相同，`repeating-linear-gradient`
只能画「同一 x 上的等间距线」，画不出逐行偏移。所以短刻度由 `fx.js` 逐个生成（36 根）。

**三级刻度**：网格每项切 4 段 = 每两个菜单项之间 3 根小刻度。往上下延长出去的两边，
每第 4 格（也就是 `MAJOR_EVERY = 4`）改画一根**大刻度**，跟钢尺的 1mm / 5mm 一样疏密相接；
项心本来就压在 0/4/8… 格上，所以那一格永远被长刻度占着，延长段与菜单段自然连成一条尺子。
长度只用比例分层，线宽统一 1px：

| 层级 | 长度 | 取值 |
|---|---|---|
| 小刻度 | `--marker-length × .4` | 26px |
| 大刻度 | `--marker-length × .56` | 36px |
| 长刻度（菜单项） | `× .7`（悬停 → `× 1.05`） | 45px / 67px |

**弧的形状**：两段**圆弧**叠加（`CURVE = 'arc'`）。

```js
circ(d, span, amp) = amp − (R − √(R² − d²))      R = (span² + amp²) / (2·amp)
① 页级  circ(d, 竖栏半高, BULGE)      横跨整栏，决定"铺满整页"的走向
② 局部  circ(d, 到首末项, BUMP)       只在 5 项之间生效，让 03 明显最突
o(y) = ① + ②
```
`circ` 就是一段真的圆：曲率处处相同，越到顶点越平，跟圆规画出来的一样。
顶点附近由 ② 那段小圆（R ≈ 850）定曲率，往外由 ① 那段大圆（R ≈ 2100）接手，
合起来是一条连续的大弧，而 03 仍然比 01 / 05 多鼓 14px。

只留 ①：5 个菜单项挤在弧顶附近，彼此只差一两像素（01 是 37.7、03 是 44），
看不出最突点；只留 ②：弧出不了这 5 项。叠加才同时满足「铺满整页」与「03 最突」。

**备选形状**（`CURVE = 'bell'`）：钟形 `shape(t) = (1 − t^CURVE_P)²`，顶点更集中、
中段更陡，两端斜率收成 0。换回钟形只需把 `CURVE` 改成 `'bell'`，其余参数照旧。

**圆弧没有「零斜率收尾」**：圆的端点上斜率不为零（这里是 0.08~0.2），
所以 01 / 05 处会有一点斜率突变 —— 比早先 `1 − t²` 的拐角轻得多，水平刻度下看不出来；
真要彻底抹平就得牺牲「圆弧」这个口径。

- 参数全在 `fx.js`：`CURVE`（`'arc'` / `'bell'`）、`BULGE`（44）、`BUMP`（8）、`CURVE_P`（仅 bell）、
  `APEX_SEC`（最突点，按 `data-sec` 找）、`ARC_OVER_PAGE`（false = 弧只跨 5 项）、
  `MAJOR_EVERY`（4 = 每 3 根小刻度加 1 根大刻度）、`TICK_TILT`（倾角增益，**0 = 全区水平**，0.8 = 垂直于弧）、
  `TICK_GAIN`（小刻度伸长比例 0.35）、`TICK_RADIUS`（小刻度响应半径 70）。
- 长刻度也吃同一个 `--arc-x`，否则弧会在每个菜单项处「断掉」；
- 刻度从首项中心对齐网格向上下铺满，与项心重合的位置跳过（那里是长刻度）；
- 网格用**格号 k 乘**出来而不是 `y += step` 累加 —— 铺满整页要几十格，累加几十次之后
  浮点误差会让「每 4 格一根大刻度」整体错位一格。

**小刻度也会响应**：鼠标扫过时按同一套 proximity（半径 70）变色 + 向右伸长，
但幅度只有长刻度的七成左右（小刻度 +35%，长刻度 45 → 67px 即 +49%），长刻度仍是主角；
大刻度取两者之间（+50.75%）。
指针监听挂在整根竖栏（`.rail`）上而不是 `ul` 上——刻度已经铺到 `ul` 之外，
挂 `ul` 的话扫到上下两端就没有反应。

实测：`--arc-x` = `37.66 / 48.42 / 52.00 / 48.42 / 37.66`（03 最突），
左端点包络 `-26 → -12 → -26`（相对 ul），整根尺子在 52px 的量程里鼓出来；
倾角全部 `0.00deg`（`TICK_TILT = 0`）；
36 根刻度覆盖 y `-235 → 585`（竖栏相对坐标，上下各留 20px）；
悬停某根小刻度时，邻近 7 根 effect = `0.04 / 0.36 / 0.78 / 0.99 / 0.80 / 0.38 / 0.05`，
被指那根 `scaleX(1.348)`、颜色转红、透明度 0.85；移开后全部归零。

**弧高上限 56**：弧把长刻度整体往右推，推到头就是编号。实测 `--arc-x` 52 时
长刻度右端到「03」字口还剩 **13px**（激活态 21px）—— 再往上推就开始「跟数字打架」。
所以 `.railnav` 有 `--arc-room: 46px`（挂在 `.rl-link` 的 padding-left 上，
`li` 是长刻度的定位基准，内边距挂在 `li` 上整条弧会断），宽屏栅格也相应从 200px 加到 240px。
想更弯：同加 `BULGE`/`BUMP` 与 `--arc-room`、栅格宽度，三者是一组。

**长刻度别再拉长**：`scaleX(0.7 + effect×0.35)`（静息 45px、悬停 67px）。早先是 `0.7 → 1.2`
（86px），激活的那一根会横穿编号，读到的是删除线而不是标尺。
左端不吃弧、右端吃弧，所以算余量要按悬停值算。

**竖栏整体竖直居中**：`.rail` 在宽屏下 `height: calc(100vh - 104px)` + `display:flex; align-items:center`，
nav 就落在顶栏以下的可见区正中；想回到贴顶，删这三行即可（`top: 84px` 保留）。

**整栏再往左压一点**：`.rail { margin-left: -24px }`，≥1340px 时 `-40px`。
只动栏自己（尺子 + 编号 + 名称），栅格列宽不变，右边正文不跟着动。
上限由 `.wrap` 的 28px 内边距决定 —— 1150px 窗口下再压就出视口了，
所以分两档，别写成一个固定值。实测尺子左缘：1440 → 88px、1200 → 4px（原本 128 / 28）。

**首页没有门牌**：其余四块都有一行 `0X ／ 名称` 的分节标题，首页没有 ——
卡片抬头是字标，再顶一行「01 首页」等于同屏两个「首页」。
锚点单独留（`<div class="sec sec-home" id="sec-home">`），导航的滚动联动要靠它找位置，
而 `.sec` 默认那 44px「段间距」对首屏是纯浪费，`.sec-home` 里归零。
再加上 `.wrap` 的 `padding-top` 34 → 20，首屏卡片从顶栏下 108px 提到 **20px**。

**第 5 项「05 设置」**：接到页底那块（数据来源 / 清空 / 环境自检）。为此在 `shell.tail()`
开头补了 `kit.section_open("settings")` 与 `kit.section_head("05", "设置", "DATA ／ ENV")`——
那块原先没有门牌，只能靠滚到底才看得见。注意设置区只有约 250px 高、紧贴页底，
所以点击它会滚到**页面最底部**（锚点无法再往上），标题落在视口下半部，这是页面长度的限制，不是 bug。

**窄屏（<1150px）**：竖栏隐藏，顶栏横向版接手。多一项后原尺寸在 1000px 会换行（顶栏 55→112px），
所以在该断点里做了三件事：去掉竖排刻度（那是竖栏的活）、内边距 `6px 8px`、头部间距 28→16。
实测 920px 仍是单行 53px。

**坑**：
- Quasar 全局 `line-height: 1.5` 会把行高从 22px 拉到 26px，尺子的节奏就断了，所以行高写死 `1.2`。
- `--li-h` 必须与实测行高一致（22px）；字号一改，`--minor-step` 要跟着重算，否则刻度会一点点偏离项心。
- 顶栏那条导航被 `display: none` 之后，右侧 chip 与身份按钮失去 `margin-left: auto` 的推力，全挤到左边 —— 补一个 `flex:1` 占位。

## 首页字标：TechText（vue-bits 组件的原生移植）

字标 `THESIS / -BENCH` 不是文字，是一块 canvas —— 移植了 vue-bits.dev 的
**TechText**。原组件是 Vue + TS，但真正干活的是一段无依赖的 canvas 代码，所以能整段搬：
`techtext.js`（与 `fx.js` 一起由 `app.py` 拼成一份注入）。

**效果有五件，全部照原实现，常数没改**：

| 效果 | 说明 |
|---|---|
| 逐字轮廓 | 指针压住的那一格实心 → 虚线矢量轮廓（`reveal='letter'`） |
| 空闲扫光 | 指针不在时一个虚拟镜头从左到右扫，扫到谁谁变轮廓（`sweep`） |
| 选择框 | 框带四角刻度滑到当前字母，框边有方点闪，框上方标 `S 35 × 51` |
| 拖拽回弹 | 按住字母能拖走，原位留虚线残影 + 虚线牵引线，松手按弹簧回位 |
| 点击涟漪 | 点一下字母往上跳，邻居依次荡一下，各自留下轮廓残影 |

**移植时只改了三处**：

1. **props 走 data-\***：`data-techtext` / `data-hollow` / `data-line` / `data-sweep` /
   `data-specks` / `data-drag` / `data-kick` / `data-labels` / `data-accent`。
2. **去掉 intro**（type / assemble / metrics）：那是进场动画，字标要一上屏就是成品。
3. **加 hollow**：把整行钉死在描边态。BENCH 那行本来就是空心，不能跟着指针变。
   它配 `data-line="solid"` —— 组件的轮廓默认是虚线，而字标的 BENCH 是实线描边。

**命中区和绘制区分开（这一条是踩坑换来的）**：

| 元素 | 高度 | 职责 |
|---|---|---|
| `.tt-line` | `0.86 × --tt-size`（= 字墨那一行） | **命中区**，两行上下相邻、绝不重叠 |
| `.tt-canvas` | `2 × --tt-size`，绝对定位居中，`pointer-events: none` | 只负责画；上下溢出的 0.57 字号给拖拽、选择框、尺寸标签 |

一开始 canvas 本身就是命中区，两行 canvas 叠了 77px：指针落在大写字母**下半笔**时，
事件被下一行那层透明 canvas 吃掉 —— 上半笔有反应、下半笔没反应，看起来像「特效被挡住」。
现在 canvas 不接事件，事件落在 `.tt-line` 上，各归各的；JS 里的 `locate()` 用 **canvas 的 rect**
换算坐标（用 host 的 rect 会整体偏上一截）。
容器高 2 倍字号是为了让组件「按 `height×0.66` 拟合」正好落 1，字号就等于 `--tt-size`。

**左右各溢出 8px**（`--tt-bleed`，CSS 与 JS 读同一个变量）：第一个字母的选择框是 `-6px`，
它上方的尺寸标签还要再往左，不给余量就贴着 canvas 左缘被切掉。
字墨起点因此从 canvas 的 8px 开始，落到页面上仍与「论文工坊」逐像素对齐（实测都是 418）。

**两个字标是两份实例**（一行一个 canvas）：THESIS 有扫光，BENCH 空心不扫（`data-sweep="0"`）
也不出尺寸标签（`data-labels="0"`，两行贴得紧，标签会盖到上一行）。
**指针压在任意一行时，所有实例的扫光都停**（`tt-hot` 计数从 `:hover` 数，不自己加减）——
否则屏上会同时出现两个选择框：一个跟指针、一个自己在扫。

**指针打架**：站内准星是四个红角括号，压在字标上会和组件自己的红框叠成两套。
所以 `html.tt-hot #tb-cursor .c { display:none }` —— 只留那个 3px 圆点当指针。

**验收**：控制台 0 error；1440 下两块 canvas `1088×272`（dpr 2）；
命中测试 `y=8/30/50` 落在第一行、`y=62/88` 落在第二行（改之前 68 以下全被第二行吃掉）；
悬停字母时 `outline → 1`、框 `43×49`、标签 `H 43 × 49`；
拖拽有残影 + 牵引线；点击抬升约 10px；1150 / 900 两档无横向溢出。

---

## 按钮的鼠标反馈（抬起来 / 压进纸里）

这套界面是「纸 + 活字」，所以按钮不靠阴影和圆角，靠**位移 + 硬投影**：

| 状态 | 线框按钮（`.line`） | 主按钮（`.line.primary`） |
|---|---|---|
| 静息 | 纸色底 / 墨字 / 1px 墨框 | 墨底 / 纸色字 |
| hover | 抬 `translate(-1px,-1px)`，右下露 3px **红**硬投影，底色翻成墨 | 同位移，投影用**墨**，底色翻成红、字转白 |
| :active | 往右下 2px，投影收掉（像压进纸里），同时爆一簇红线头（`data-fx=spark`） | 同 |

投影是 0 模糊的纯色块，`transition` 只有 120ms、只动 transform / box-shadow / 背景 / 颜色，
不碰布局，所以相邻按钮不会互相推。`prefers-reduced-motion` 下位移全关，只留变色。

另外两件跟鼠标有关的事：

- **准星包围**：按钮带 `data-cursor-snap`（fx.js 新增的），站内那四个红角括号会收到按钮边框上，
  但不显示文字标签（按钮自己写着字，再贴一行是重复）。
- **上传框的 `add_box`**：那个「黑底白加号」不是画出来的方块，是 Material Icons 的 `add_box`
  字形（本身就是实心方框挖一个加号）。所以不给它加底板，hover 只把字形变红 + 抬 1px，
  并把 Quasar 的 `.q-focus-helper`（一圈圆角灰晕）关掉。

**踩坑（值得记）**：这几个按钮的字原本是**蓝色**的 —— `ui.button` 默认 `color='primary'`
会给根节点挂 `.text-primary`，而 Quasar/NiceGUI 这条规则在 **`@layer`** 里。
CSS 的层叠规则里，**带 `!important` 的分层声明优先于不分层的 `!important`**，
所以我们在 theme.css 里写 `color: var(--bg) !important` 也压不住它（背景色能压住，字色压不住）。
解法不是加更多 `!important`，而是从源头去掉：`ui.button(..., color=None)`。

**同一个坑的第二种表现**：`--q-*` 主题色。theme.css 里写过
`body { --q-primary: #111111 }`，**长期没生效** —— Quasar 把它挂在 `body.body--light`
（比 `body` 选择器更具体），NiceGUI 又用行内样式再覆盖一遍，实测一直是 `#5898d4` 的蓝。
单选、复选、下拉箭头、输入框聚焦于是全是蓝的，跟纸感打架。
正解是 `app.py` 里的 `ui.colors(primary='#111111', accent='#E30613', …)` ——
它写 `body` 的 style 属性，优先级最高。现在实测 `--q-primary = #111111`、单选圆点 = 墨色。

---

## 提示条（toast）统一在右上角

`ui.notify` 的 `position` 默认是 `bottom` —— 而页面底部正是提问框和「提交问题」，
提示会压住用户下一步要按的东西。所以收口到 `kit.notify()` 一处：

```python
def notify(message, **kwargs):        # tb/kit.py
    ui.notify(message, position="top-right", classes="tb-toast", **kwargs)
```

15 个调用点全走它（`tb/qa.py` 9 处、`rehearsal.py` 3 处、`shell.py` 1 处、`writing.py` 2 处），
以后新增提示别再直接写 `ui.notify`，否则漏一个就从底下冒出来。

Quasar 的提示容器是 `fixed; top:0`，而顶栏 sticky 高 55px，不挪就会盖住右上角的身份 chip，
所以 `theme.css` 末尾有一条：

```css
body .q-notifications__list--top { top: 66px !important; }
```

实测 1440 / 1150 / 900 三档：提示顶边 76px、距顶栏 21px、距右边缘 10px，无横向溢出。
多个提示在同一条 list 里纵向堆叠，间距由 Quasar 自己管。

---

## 数字概览：从「四格仪表盘」改成台账（kit.kpi）

原来是一排四个等宽格子（2px 墨框 + 竖向细线分隔，数字 26px），和这一页其余部分
—— 待办队列、审核列表，都是「一行一件事」的台账语气 —— 两套语言并排，
格子那块就成了最扎眼的一块。现在改成与队列同构的**台账**：

```
KPI ／ 四数概览                                    SCOPE ／ ALL
───────────────────────────────────────────────────────────────
34  REC  答疑记录 ·········································  [TOTAL]
15  ASK  我的提问 ·········································  [MINE]
 4  STU  学生 ···········································  [ROSTER]
 4  RISK 高风险主题 ·········································  [ALERT]
```

一行读一条：**值（mono 19px/900）→ 红色短代号 → 中文标签 → 虚线引导线 → 右侧小标签**。
行间细线 `--line-soft`，表头底线用墨色 1px，外框 2px 墨 + 右上 18px 切角（和卡片同一套）。
虚线引导线填补「标签短、行很长」的空档 —— 目录页的那套办法，而不是硬把文字拉开。

`kit.kpi(items, head, right)`，items 每行 `(值, 中文标签, 附加类, 红色代号, 右侧标签)`，
后两项可省。`附加类 "red"` 会同时把值、代号、右侧标签标红 —— 高风险/待办数就是靠它亮的。
五个调用点全部改齐：home 四数 / 答疑台学生 / 答疑台老师（`SORT ／ PRIVATE FIRST`，
和待办队列那张表的右标签同一个词）/ 预演台 / 写作台。

行高 34px（padding 7px），四行 + 表头 ≈ 166px，比原来的格子条高 84px —— 这是
「一格一事」换成「一行一事」的固定代价，换来的是和队列同一种读法。

---

## 顶栏身份：GlideSelect（vue-bits 组件移植）

顶部那个 `学生 · 陈同学` 不再是「按钮 + 弹层 + 角色单选 + 确认」，而是一个真正的
[GlideSelect](https://vue-bits.dev/components/glide-select) —— 点 chip，面板从它右下角长出来，
悬停时一条浅灰药丸跟着指针滑，松手即切换身份。

**组件怎么搬的**：它没有 Vue 响应式逻辑（props 进、DOM 出，状态全在闭包里），所以整段搬到
`glideselect.js`，几何常数一个没改：`PAD 4 / GAP 1 / MENU_GAP 6`、
`sm 28·26·12 / md 32·30·13 / lg 44·40·14`、出场面板 `pop` 180ms、药丸 `glide` 220ms
（`cubic-bezier(.23,1,.32,1)`）。三处差异：props 走 `data-gs-*`、图标换内联 SVG（不再依赖
`@hugeicons`）、选中后派发 `tb-gs-pick` 事件。

**事件怎么回服务端**（这是唯一的新机制）：

```python
holder = ui.html('<span class="idchip-slot" data-gs-options="…" data-gs-value="…"></span>')
holder.on("tb-gs-pick", on_pick, js_handler="(e) => emit(e.detail)")
```

默认的 `js_handler` 会把整个 `Event` 序列化，拿不到 `detail`，所以必须显式 `emit(e.detail)`。
`on_pick` 只做一件事：拆 `老师|张老师` → `state.set_actor` → `on_change()`（五个 refreshable 一起刷）。
chip 上的文案由 JS 自己改，**顶栏不整块刷新**，否则会打断滑动动画。

**配色**：组件默认是深色面板（`#27272a`），这里接到纸感上 ——
`surface` 白纸、`text` 墨、`highlight` `#D9D7D0`（悬停药丸 + 选中行 + chip 悬停）、
`accent` 红（选中行那个勾），边框 2px 墨、圆角 0。字号沿用原来的 mono 10px / 字距 .12em。

**四个踩点**（都在 `glideselect.js` 里留了注释）：

1. `pointerdown` 里**不要**手写 `trigger.focus()` —— Chrome 会把这次聚焦记成「键盘聚焦」，
   chip 上那个 `:focus-visible` 红框会一直挂着。点选后也不回焦（键盘选中才回焦）。
2. 面板打开期间给 `html` 加 `gs-open`，CSS 收掉站内准星的四个角括号；
   否则角括号跟着药丸一起动，像第二个选择框。
3. chip 带 `data-cursor-snap`，准星会收到 chip 边框上（和按钮同一套手感）。
4. 菜单 `z-index: 60` > 顶栏 50，并且距 chip 6px —— 会压住顶栏那条 2px 黑线，
   这是故意的：面板属于顶栏，不该被顶栏的边线切开。

**验收**：6 行（4 学生 + 2 老师），点选 → chip 变「老师 · 张老师」、答疑台 tab 从
「我的待答」变「待办 / 我的学生 / 沉淀库」、字标 canvas 22705 / 10919 像素仍在画、38 根刻度在；
刷新后仍停在张老师（`app.storage.user`）；点外部关闭、Esc 关闭、↑↓ + Enter 可选、首字母跳转可用；
1150 / 900 两档无横向溢出；0 console error。

---

## 结构

```
nicegui-lab/
  app.py            入口：单页装配 + 五个 refreshable 区块
  theme.css         设计 token + Quasar 覆盖
  fx.js             五个效果（原生 JS，零依赖）
  techtext.js       首页字标：TechText 的 canvas 移植
  glideselect.js    顶栏身份下拉：GlideSelect 的原生移植
  run.bat           启动
  tb/
    kit.py          排版基元、横条图、流式工具、统一 notify
    state.py        身份（app.storage.user）与标签页级临时结果
    shell.py        顶栏 / 身份下拉 / 尾巴 / 页脚
    home.py         01 首页
    qa.py           02 答疑台（学生 + 老师 + 审核）
    writing.py      03 写作台
    rehearsal.py    04 预演台
```

---

## 九个坑（按踩到的顺序，都修了）

1. **`.ring` 撞 Tailwind。** NiceGUI 自带 Tailwind，`ring` 是"一圈 box-shadow"的工具类，
   圆环外面凭空多一个 1px 方框。改名 `ringbox`。**通用词类名在自带工具库的框架里都是地雷。**
2. **`.nicegui-content` 与 `.q-tab-panel` 默认 `align-items: flow-start`。**
   子元素按内容宽收缩：顶栏只占 526px、表单两列被压成 223px。
   凡是容器层都要补 `align-items: stretch`。
3. **Quasar 主色是蓝。** 按钮/上传框/开关默认全是蓝的。改 `--q-primary` 等变量，
   而不是逐个覆盖组件 —— 变量是 Quasar 自己的契约。
4. **`bg-*` 工具类是 `!important`。** 给上传框传 `color=dark` 会挂 `bg-dark`，
   后写的规则抢不过。正解不是堆选择器，是别传那个 prop。
5. **`ui.checkbox` 带 `loopback`。** 点击后本地翻转被服务端值压回，实测 `checked` 永远 False。
   入库门禁不能挂在"点了没反应"的控件上 → 改成自控按钮 + **服务端强制校验**。
6. **事件处理器里现建元素不会出现在视线里。** AI 草稿真的生成了（DB 有 173 字），
   但页面空白：`ui.html()` 在 async 处理器里创建，挂不到当前位置。
   → 容器在渲染期预建，处理器只改文字/显隐。
7. **`Element.clear()` 不保证立刻摘子节点。** 身份弹层里出现两个「确认切换」。
   → 改用 `@ui.refreshable`，天然只有一份。
8. **`UploadEventArguments` 只有 `.file`，没有 `.content`。** 旧写法 `hasattr(e.content, …)`
   在取属性那一步就抛 `AttributeError`，上传**静默失效**：页面停在空态，看起来像"这里只摆了固定说明"。
   正确写法是 `await e.file.read()`（async，返回 bytes），文件名在 `e.file.name`。
9. **`theme.css` 被整段复制过两遍（394 条规则 → 去重后 206）。** 后一份旧副本盖住前一份，
   表现是「改了 CSS 页面没变」——`.rail-item` 和 `.tb-nav.lsnav{display:none}` 各被坑一次。
   处理：按 `(媒体查询, 选择器)` 合并、同 key 的声明按出现顺序拼接并放到最后一次出现的位置
   （级联等价），注释保留。换文件前拍 41 个元素 × 26 个属性的计算样式快照，换后比对差异 0 条才落地。
   **覆盖类规则（如 `display:none`）应当放在文件末尾。**

---

## 与 Streamlit 版的差异，以及必须知道的三件事

1. **单进程 asyncio。** Streamlit 每会话一线程，阻塞只卡自己；NiceGUI 里任何同步阻塞
   （调模型、解析 docx、写库）会卡住所有人。所以代码里到处是
   `await asyncio.to_thread(...)`，流式则整条丢进线程 + 队列回传。**这不是装饰。**
2. **`storage_secret` 是必需的。** `app.storage.user` 靠它签名 cookie；不设则身份刷新即丢。
   当前值写死在 `app.py`，上真实环境必须换。
3. **两个服务别同时写同一个库。** `core/qa_store.session()` 是裸 `sqlite3.connect`，
   没开 WAL、默认 5 秒忙等。读没事，**同时写**会遇到 `database is locked`。
   演示时只开一个：要么 8501（Streamlit），要么 8600（这个）。

**标记位置：顶栏。** 曾经试过"页面顶部一行细字"和"页脚"，最后落在顶栏的 chip 里：
它是 sticky 的，滚到哪都看得见；只占一个 chip 的位置；而且仍在顶部，
所以技术文档 221、部署说明 107 里「页面顶部标明」那句话继续成立，材料不用改。

还有一条不算差异但要写清楚：**身份切换不是鉴权。** 它只决定"看哪批数据"，
任何人点两下就能变成张老师 —— 这和 Streamlit 版完全一致，生产环境要接学校统一认证。

---

## 下一步（按性价比）

1. **真登录**：`app.storage.user` 已经是个会话容器，接 OAuth / CAS 只需换 `state.current_actor()`。
2. **多进程**：多人同时用要上 `uvicorn --workers`，并把 SQLite 换成 WAL 或独立数据库。
3. **把 Streamlit 版留作对照**：两份共用 `core/`，评审时可以现场演示"业务层与框架无关"。

## SwipeRow：通知行的滑动手感（swipe-row.js）

vue-bits `SwipeRow` 的原生移植，用在消息中心的通知行：往左滑露出「已读／删除」，
滑到底红块起跳铺满整行，松手行折叠删除。物理常数一项没改：

- `HYST 10`（横竖判向死区）、`FLICK 110`（甩动速度阈值）、`DECEL 0.998 / VMAX 1500`（松手速度投影）
- `resistance 0.55`（抽屉外的橡皮筋）、`commitAt 0.6`（露出 60% 行宽即起跳）、`collapseMs 200`
- 弹簧是自己写的半隐式欧拉积分（ζ=1-bounce、ω0=2π/duration，240Hz 子步），
  顶了 motion-v 的 `spring(duration, bounce)`，省掉整个动画库

与 Vue 版的差异：props 走 data-*；图标内联 SVG（不引 @hugeicons）；
动作经 `CustomEvent('tb-swipe')` 冒泡到面板，服务端 `panel.on(..., js_handler="(e) => emit(e.detail)")`
接收——**payload 在 `e.args` 里**（和 shell.on_pick 同一形态，直接 e.get 会静默拿到 undefined）。

两个移植时踩的坑：

1. **行高不能挂载时量一次**：MutationObserver 在空壳刚插入就触发，此刻服务端的行内容
   还没到、offsetHeight=0。用 ResizeObserver 盯着行面，内容到了自动补高（折叠中跳过）。
2. **var 提升顺序**：`stopSpringSpread()` 在 `var stopSpringSpread = null` 赋值前被调用
   就是 `not a function`——动画句柄声明必须放在使用点之前。

拖过的松手会吞掉紧随的 click（capture + once，80ms 保险），避免「想删却点开了通知」；
未拖的原地点击照常走行内容的跳转。抽屉关闭态的交互保留：点开着行时点行面收抽屉。

服务端动作：`del` → `notify_store.delete(nid)`，延迟 250ms 再重建列表（等折叠播完）；
`read` → `mark_read(nid)`，铃铛红点即时减一。「清空示例数据」现在会连通知一起清。

## 悬浮便签窗（memo-widget.js + tb/memo.py）

贴边吸附球 + 展开待办卡，SpringCheck（vue-bits）移植。规格全文见工作区 `PROMPT-memo.md`。

- **球**：36×56 竖签贴边露 18px，mono 数字 = 未完成数；拖拽 HYST=10 判向
  （<10px 算点击）；松手吸最近边 + 弹簧回弹（0.3/0.2），边和垂直位置（比例）持久化
- **卡**：320×420，从贴边侧长出（transform-origin 跟边）；输入回车添加、Esc/点外收起；
  已完成沉底（红色删除线保留可见）；底部「清已完成」
- **SpringCheck**：一个弹簧值 t 驱动五处样式（填充/外框涌出/对勾 dashoffset/
  文字透明度/删除线 scaleX）。常数照搬：VISUAL 0.2 / RULE_END 0.84 / SWELL 0.35 /
  strikeLag 0.12 / doneOpacity 0.42；motion bounce = 1−ζ(0.2)，ζ≈0.456。
  弹簧积分器同 swipe-row（ζ=1−bounce、ω0=2π/dur、半隐式欧拉）。
  纸墨配色翻转：墨填充、纸白对勾、**红删除线**（全站"红=信号"）
- **行删除**：复用 SwipeRow 新增的 `data-swipe-single="1"` 单动作模式
- **数据**：`app.storage.user`，键 `memo::{role}|{name}` —— 切身份换清单，师生不串；
  客户端权威（弹簧不等服务端），每次变更发全量 `{items, side, topFrac}` 落盘；
  初始数据挂 holder 的 `data-memo` 属性（**ui.html 里放 `<script>` 会被 NiceGUI 拒收**）
- **层级**：GhostFibers 2000 < 顶栏 2100 < 便签 2200

**两个移植坑（值得记）**：

1. **pointer 捕获必须懒**：pointerdown 就 `setPointerCapture` 的话，pointerup 被重定向到
   行 DIV，click 目标跟着变 —— 行内容里的按钮（SpringCheck）收不到点击。
   捕获挪到 HYST 判定拖拽成立之后再做；跟踪靠 window 级监听本来就不需要捕获。
2. **fixed 元素必须给垂直锚点**：`.memo-card` 只写了 `right` 没写 top/bottom，
   卡停在文档流的静态位置（实测 y=2922 页底）。fixed ≠ 自动居中，缺锚点就是 static 位。

## 低动效模式（第一梯队②）

设置页「环境自检」块尾的开关：低配机房的兜底。值存 `app.storage.user`（跟浏览器走，
本机设置不随身份变）；生效只需要 `html.tb-lowfx` 一个类：

- **背景纤维**：`#gf-bg display:none` —— ghostfibers 的 IntersectionObserver
  在不可见时自动停 rAF、恢复显示自动续帧，这里只管藏；
- **按钮火花**：fx.js `burst()` 见类即撤；
- **字标扫光**：techtext.js 的 sweeping 条件见类即停（悬停逐字轮廓不受影响）。

开合即时生效（handler 里 run_javascript 切类），刷新持久。
