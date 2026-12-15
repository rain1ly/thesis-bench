"""01 首页 —— 十秒内说清「这是什么、三层各自走到哪、谁在等我」。

首页所有"我的"数字都跟着身份走。只让右下角队列变的话，切完身份
整页看上去几乎没动静，像装饰 —— 这一条是从 Streamlit 版继承的判断。
"""

from __future__ import annotations

from datetime import date, datetime

from nicegui import ui

from core import identity, qa_store, rehearsal, rehearsal_store

from . import kit


def _wait_text(created: str) -> str:
    """把「什么时候提的」换算成「等了多久」。只有后者能驱动动作。"""
    try:
        t = datetime.strptime(created[:16], "%Y-%m-%d %H:%M")
    except Exception:  # noqa: BLE001
        return ""
    mins = int((datetime.now() - t).total_seconds() // 60)
    if mins < 0:
        return ""
    if mins < 60:
        return f"{mins}M"
    if mins < 24 * 60:
        return f"{mins // 60}H{mins % 60:02d}"
    return f"{mins // (24 * 60)}D"


def _queue_row(r) -> str:
    wait = _wait_text(r.created_at) or "—"
    tag = "PRIV" if r.is_private else "POOL"
    cls = "priv" if r.is_private else "pool"
    return (
        f'<div class="q-row"><span class="q-wait">{kit.esc(wait)}</span>'
        f'<span class="q-body"><span class="q-who">{kit.esc(r.student)} · {kit.esc(r.category)}</span>'
        f'<span class="q-text">{kit.esc(r.question[:42])}</span></span>'
        f'<span class="q-tag {cls}">{tag}</span></div>'
    )


def render(actor, refresh=None) -> None:
    records = qa_store.list_records()
    stat = qa_store.stats()
    reh = rehearsal_store.stats()
    risks = rehearsal.build_profile(records)
    high = sum(1 for t in risks if t.level == "高")
    coverage = int(round(reh["coverage"] * 100)) if reh["points_total"] else 0

    # ── 首用引导卡（第二梯队⑤）：storage 记标志，只出现一次，点掉即永别 ──
    seen_intro = True
    try:
        from nicegui import app
        seen_intro = bool(app.storage.user.get("seen_intro"))
    except Exception:
        seen_intro = True   # 存储不可用就不显示，别让引导卡闪现

    def dismiss_intro() -> None:
        try:
            from nicegui import app
            app.storage.user["seen_intro"] = True
        except Exception:
            pass
        if refresh:
            refresh()

    if actor.is_teacher:
        inbox = identity.inbox(records, actor.name)
        pool = identity.public_pool(records)
        queue = inbox[:3]
        queue_title = "待我处理"
        qa_nums = f"待我处理 {len(inbox):02d} ／ 公开池 {len(pool):02d}"
        my_label, my_value = "待我处理", len(inbox)
    else:
        own = [r for r in records if r.student == actor.name]
        waiting = [r for r in own if not r.final_answer]
        queue = waiting[:3]
        queue_title = "我的待答"
        qa_nums = f"我的提问 {len(own):02d} ／ 待答 {len(waiting):02d}"
        my_label, my_value = "我的提问", len(own)

    # 首页不要门牌（01 首页 ／ MODE）—— 卡片抬头本身就是一块字标，
    # 再加一行标题等于同一屏两个「首页」。锚点单独留着，导航滚动联动要用。
    ui.html('<div class="sec sec-home" id="sec-home"></div>')

    # ── 首用引导卡：三步走。评委第一次打开也能 10 秒上手 ──
    if not seen_intro:
        with ui.element("div").classes("card intro-card"):
            with ui.element("div").classes("inner"):
                ui.html('<div class="eyebrow">第一次来 ／ 三步走</div>')
                ui.html(
                    '<div class="intro-steps">'
                    "<div><b>01 答疑台</b>把卡壳的问题丢进去——AI 起草、老师改完才入库，"
                    "你拿到的每个答复都带着来源。</div>"
                    "<div><b>02 写作台</b>传一份 docx，四类确定性检查告诉你文档哪几处站不住。</div>"
                    "<div><b>03 预演台</b>按你的答疑史出题练答辩，练完拿一页准备清单走。</div>"
                    "</div>"
                )
                kit.line_button("知道了，不再显示", on_click=dismiss_intro)

    queue_html = "".join(_queue_row(r) for r in queue) or (
        '<div class="q-row"><span class="q-body"><span class="q-text">队列是空的。</span></span></div>'
    )
    dash = coverage * 3.267  # 2πr，r=52

    chain = "".join(
        f'<a class="cv-node" href="#sec-{sid}" data-fx="magnet" data-cursor-label="{no} ／ {name}">'
        f'<span class="n-no">{no}</span><span class="n-name">{name}</span></a>'
        + ('<span class="cv-dash"></span>' if i < 2 else "")
        for i, (sid, no, name) in enumerate(
            (("qa", "02", "答疑台"), ("writing", "03", "写作台"), ("rehearsal", "04", "预演台"))
        )
    )

    ui.html(f"""
    <div class="hero rise">
      <div class="card"><div class="inner">
        <div class="mast">
          <div class="mast-meta">NO. <b>001</b><br>DATE <b>{date.today():%Y.%m.%d}</b><br>BUILD <b>DEMO</b></div>
          <!-- 字标交给 TechText（techtext.js）：canvas 逐字渲染，
               指针压住的那一格实心→虚线轮廓，指针离开后自己扫光；
               按得住字母能拖走、松手弹回，点一下往上跳并给邻居带一波涟漪。
               BENCH 那一行 data-hollow="1" —— 它本来就该是空心，不跟着指针变。
               --tt-size 是字号，容器高在 CSS 里按 1.52 倍给（组件按 height×0.66 拟合）。 -->
          <h1 class="mast-ttl" aria-label="THESIS -BENCH">
            <span class="tt-line" data-techtext="THESIS" data-accent="#E30613"></span>
            <span class="tt-line" data-techtext="-BENCH" data-hollow="1" data-line="solid"
                  data-sweep="0" data-labels="0" data-accent="#E30613"></span>
          </h1>
          <div class="mast-sub">
            <span class="hl">论文工坊</span>
            <span class="tag">// interface for advising ／ 写出来之前 · 先知道卡在哪</span>
          </div>
        </div>
        <p class="lede">
          学生自己看不出问题，导师只有半小时。这套工具只做一件事：
          <b>让他知道自己卡在哪</b>。三层闭环，上一层的产出是下一层的输入——
          问过什么、文档哪几处站不住、答辩会被追问什么。
        </p>
        <div class="chain" style="margin-top:22px">{chain}</div>
      </div></div>
      <div class="card"><div class="inner" style="padding:20px">
        <div class="ringbox">
          <svg width="150" height="150" viewBox="0 0 120 120">
            <circle cx="60" cy="60" r="52" fill="none" stroke="#E4E2DB" stroke-width="8"/>
            <circle cx="60" cy="60" r="52" fill="none" stroke="#111111" stroke-width="8"
                    stroke-dasharray="{dash:.1f} 999" stroke-linecap="butt"
                    transform="rotate(-90 60 60)"/>
            <text x="60" y="60" text-anchor="middle" dominant-baseline="central"
                  font-size="26" font-weight="900" fill="#111111"
                  font-family="ui-monospace, Consolas, monospace"
                  data-fx="countup" data-to="{coverage}">{coverage}</text>
          </svg>
          <div class="cap">COVERAGE ／ 要点覆盖</div>
        </div>
        <div class="queue-head">{kit.esc(queue_title)}</div>
        <div class="queue">{queue_html}</div>
      </div></div>
    </div>
    """)

    kit.kpi(
        [
            (str(stat["total"]), "答疑记录", "", "REC", "TOTAL"),
            (str(my_value), my_label, "", "ASK", "MINE"),
            (str(stat["students"]), "学生", "", "STU", "ROSTER"),
            (str(high), "高风险主题", "red" if high else "", "RISK", "ALERT"),
        ],
        head="KPI ／ 四数概览",
        right="SCOPE ／ ALL",
    )

    ui.html(f"""
    <div class="grid3 rise" style="margin-top:14px">
      <div class="card tile"><div class="inner">
        <div class="no">02 ／ 答疑台</div>
        <h3>问过什么，就是卡在哪</h3>
        <p>提问定三件事：分类、交给谁、公开还是隐私。AI 起草、导师定稿，AI 不裁决。</p>
        <div class="stat">{kit.esc(qa_nums)}</div>
      </div></div>
      <div class="card tile"><div class="inner">
        <div class="no">03 ／ 写作台</div>
        <h3>四类确定性检查</h3>
        <p>文献双向引用、图表悬空、章节结构失衡、标题承诺没兑现。不调模型，同一份文档永远同一份清单。</p>
        <div class="stat">4 RULES ／ DOCX</div>
      </div></div>
      <div class="card tile"><div class="inner">
        <div class="no">04 ／ 预演台</div>
        <h3>把困惑史变成答辩题</h3>
        <p>问得最多、跨度最大的主题先出题。答完只看要点覆盖，不打分。</p>
        <div class="stat">{reh['questions']:02d} Q ／ {coverage} PCT</div>
      </div></div>
    </div>
    """)
