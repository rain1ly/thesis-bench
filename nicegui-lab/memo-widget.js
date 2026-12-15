/* 悬浮便签窗 —— 球（贴边吸附）+ 卡（待办清单）+ SpringCheck 移植。
   规格见 PROMPT-memo.md。要点：
   · SpringCheck：vue-bits 同名组件移植。一个弹簧值 t 驱动填充/外框/对勾/
     删除线/文字透明度五处样式；常数照搬（VISUAL 0.2 / RULE_END 0.84 /
     SWELL 0.35 / strikeLag 0.12 / doneOpacity 0.42）；
     弹簧复用 swipe-row.js 的积分器写法（ζ=1-bounce、ω0=2π/duration），
     motion-v 不进依赖。配色按纸墨语义翻转：填充墨色、对勾纸白、删除线红。
   · 球：36×56 竖签贴边露 18px；拖拽 HYST=10 判向（<10px 算点击）；
     松手吸最近边（左/右）+ 垂直位置按比例记住。
   · 数据：客户端权威 —— 增/勾/删即时渲染，全量 {items, side, topFrac}
     发 tb-memo 给服务端落 app.storage.user；服务端不回流（回流打断弹簧）。
   · 行删除复用 SwipeRow（data-swipe-single 单动作模式），事件冒泡到卡统一收。 */
(function () {
  'use strict';

  var REDUCE = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ── 弹簧（与 swipe-row.js 同式：半隐式欧拉，240Hz 子步）────────── */
  function spring(step, from, to, velocity, duration, bounce, done) {
    if (REDUCE) {
      step(to, 0);
      if (done) done();
      return function () {};
    }
    var zeta = Math.min(1, Math.max(0.05, 1 - (bounce || 0)));
    var w0 = (2 * Math.PI) / duration;
    var x = from, v = velocity || 0;
    var last = performance.now(), elapsed = 0, raf = 0, killed = false;
    function frame(now) {
      if (killed) return;
      var dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      elapsed += dt;
      var sub = Math.max(1, Math.ceil(dt / (1 / 240)));
      var h = dt / sub;
      for (var i = 0; i < sub; i++) {
        var a = -w0 * w0 * (x - to) - 2 * zeta * w0 * v;
        v += a * h;
        x += v * h;
      }
      step(x, v);
      if (elapsed > duration * 2 || (Math.abs(x - to) < 0.15 && Math.abs(v) < 12)) {
        step(to, 0);
        if (done) done();
        return;
      }
      raf = requestAnimationFrame(frame);
    }
    raf = requestAnimationFrame(frame);
    return function () { killed = true; cancelAnimationFrame(raf); };
  }
  function clamp01(v) { return Math.min(1, Math.max(0, v)); }
  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  /* ── SpringCheck ────────────────────────────────────────────────────
     t=0 未选 → t=1 已选。motion 的 bounce=1-ζ(0.2)≈0.544、周期 0.2s。 */
  var SC = { VISUAL: 0.2, RULE_END: 0.84, SWELL: 0.35, LAG: 0.12, DONE_OP: 0.42 };
  var TICK_D = 'M20 6L9 17l-5-5';

  function springCheck(item, onToggle) {
    var row = document.createElement('button');
    row.type = 'button';
    row.className = 'sc';
    row.setAttribute('role', 'checkbox');
    row.setAttribute('aria-checked', item.done ? 'true' : 'false');
    row.innerHTML =
      '<span class="sc-boxwrap"><span class="sc-box">' +
      '<span class="sc-ring"></span><span class="sc-fill"></span>' +
      '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + TICK_D + '" pathLength="1" stroke-dasharray="1"/></svg>' +
      '</span></span>' +
      '<span class="sc-wordwrap"><span class="sc-word">' + esc(item.text) + '</span>' +
      '<span class="sc-rule"></span></span>';
    var box = row.querySelector('.sc-box');
    var fill = row.querySelector('.sc-fill');
    var path = row.querySelector('path');
    var word = row.querySelector('.sc-word');
    var rule = row.querySelector('.sc-rule');
    var t = item.done ? 1 : 0;
    var stop = null;

    function paint(v) {
      var held = clamp01(v);
      fill.style.transform = 'scale(' + Math.max(v, 0) + ')';
      box.style.transform = 'scale(' + (1 + SC.SWELL * Math.max(0, v - 1)) + ')';
      path.style.strokeDashoffset = String(1 - held);
      word.style.opacity = String(1 - (1 - SC.DONE_OP) * held);
      rule.style.transform = 'scaleX(' + clamp01((held - SC.LAG) / (SC.RULE_END - SC.LAG)) + ')';
    }
    paint(t);

    row.addEventListener('click', function () {
      item.done = !item.done;
      row.setAttribute('aria-checked', item.done ? 'true' : 'false');
      var from = t, target = item.done ? 1 : 0;
      // motion 的 bounce = 1 - ζ(0.2)：ζ = -ln(0.2)/√(π²+ln²0.2) ≈ 0.456
      var zeta = 0.456;
      if (stop) stop();
      stop = spring(function (nv) { t = nv; paint(nv); },
        from, target, 0, SC.VISUAL, 1 - zeta,
        onToggle);   // 弹簧落定后再回调（沉底要等画完）
    });
    return row;
  }

  /* ── 挂载 ─────────────────────────────────────────────────────────── */
  /* 切身份会重建 .memo-root，球/卡却挂在 body 上不跟着走 —— 不清理的话
     每切一次就多一个球。挂载前先拆掉「根已失联」的旧实例（含全局监听器）。 */
  var REGISTRY = [];

  function mount(root) {
    if (root.__memoBound) return;
    root.__memoBound = 1;
    for (var r = REGISTRY.length - 1; r >= 0; r--) {
      if (!REGISTRY[r].root.isConnected) REGISTRY[r].destroy();
    }
    REGISTRY.length = 0;
    REGISTRY.push({ root: root, destroy: null });
    var self = REGISTRY[0];
    var data = { items: [], side: 'right', topFrac: 0.62 };
    var raw = root.getAttribute('data-memo');
    if (raw) {
      try { data = JSON.parse(raw); } catch (e) { /* 空数据按默认来 */ }
    }
    var items = (data.items || []).filter(function (it) { return it && it.text; });
    var side = data.side === 'left' ? 'left' : 'right';
    var topFrac = Math.min(0.9, Math.max(0.1, Number(data.topFrac) || 0.62));
    var open = false;

    function persist() {
      root.dispatchEvent(new CustomEvent('tb-memo', {
        bubbles: true,
        detail: { items: items, side: side, topFrac: topFrac }
      }));
    }
    function undone() {
      var n = 0;
      for (var i = 0; i < items.length; i++) if (!items[i].done) n++;
      return n;
    }

    /* ── 球 ── */
    var ball = document.createElement('div');
    ball.className = 'memo-ball';
    ball.setAttribute('data-side', side);
    ball.innerHTML =
      '<span class="memo-ball-no">0</span><span class="memo-ball-tag">MEMO</span>';
    document.body.appendChild(ball);

    var W = 36, SHOW = 26;   // 常态露出量：18 太含蓄，贴边球经常被忽略
    function placeBall() {
      var vw = window.innerWidth, vh = window.innerHeight;
      ball.style.left = (side === 'right' ? vw - SHOW : SHOW - W) + 'px';
      ball.style.top = Math.round(topFrac * vh - 28) + 'px';
    }
    function paintBall() {
      var n = undone();
      ball.querySelector('.memo-ball-no').textContent = String(n);
      ball.setAttribute('data-empty', n === 0 ? '1' : '0');
    }

    /* ── 卡 ── */
    var card = document.createElement('div');
    card.className = 'memo-card';
    card.innerHTML =
      '<div class="memo-card-head"><span class="memo-card-ttl">便签 ／ MEMO</span>' +
      '<span class="memo-card-count"></span>' +
      '<button type="button" class="memo-x" aria-label="收起">×</button></div>' +
      '<div class="memo-inputwrap"><input class="memo-input" type="text" ' +
      'placeholder="记一笔，回车添加" maxlength="200"></div>' +
      '<div class="memo-list"></div>' +
      '<div class="memo-foot"><button type="button" class="memo-clear">清已完成</button>' +
      '<span class="memo-foot-n mono"></span></div>';
    document.body.appendChild(card);
    var listEl = card.querySelector('.memo-list');
    var input = card.querySelector('.memo-input');

    function paintMeta() {
      var n = undone();
      card.querySelector('.memo-card-count').textContent = n + ' 待办';
      card.querySelector('.memo-foot-n').textContent = n + ' ／ ' + items.length;
      card.querySelector('.memo-clear').style.visibility = items.length ? 'visible' : 'hidden';
      paintBall();
    }

    /* 行：SwipeRow 单动作壳，TBSwipe 的 MutationObserver 会自动接上 */
    function sortItems() {
      var done = items.filter(function (it) { return it.done; });
      var todo = items.filter(function (it) { return !it.done; });
      return todo.concat(done);
    }
    function buildRow(it) {
      var host = document.createElement('div');
      host.className = 'sw';
      host.setAttribute('data-nid', String(it.id));
      host.setAttribute('data-swipe-single', '1');
      var row = document.createElement('div');
      row.className = 'sw-row memo-row';
      host.appendChild(row);
      row.appendChild(springCheck(it, function () {
        // 弹簧画完再沉底：把这项挪到清单尾部并重排 DOM
        persist();
        paintMeta();
        if (it.done) {
          setTimeout(function () {
            // 只在仍然勾着时沉（用户可能又点回去了）
            if (it.done) rebuild(false);
          }, 380);
        }
      }));
      // 备忘录 ↔ 准备清单打通：转出即从便签移除（和删除同一套 rebuild+persist），
      // 服务端收到 tb-memo-conv 后写进 checklist 的补充项。
      var conv = document.createElement('button');
      conv.type = 'button';
      conv.className = 'memo-conv';
      conv.textContent = '转清单';
      conv.title = '转入答辩准备清单（预演台可查看）';
      conv.addEventListener('click', function (ev) {
        ev.stopPropagation();          // 别惊动 SwipeRow / 卡片的其他监听
        root.dispatchEvent(new CustomEvent('tb-memo-conv', {
          bubbles: true,
          detail: { text: it.text }
        }));
        removeById(it.id);
      });
      row.appendChild(conv);
      return host;
    }
    function rebuild(paintCounts) {
      listEl.innerHTML = '';
      sortItems().forEach(function (it) { listEl.appendChild(buildRow(it)); });
      if (paintCounts !== false) paintMeta();
    }

    function add(text) {
      items.push({ id: Date.now(), text: text, done: false });
      rebuild();
      persist();
    }
    function removeById(id) {
      items = items.filter(function (it) { return it.id !== id; });
      rebuild();
      persist();
    }

    input.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' && input.value.trim()) {
        add(input.value.trim());
        input.value = '';
      } else if (e.key === 'Escape') {
        setOpen(false);
      }
      e.stopPropagation();   // 别让页面级快捷键抢走
    });
    card.querySelector('.memo-x').addEventListener('click', function () { setOpen(false); });
    card.querySelector('.memo-clear').addEventListener('click', function () {
      items = items.filter(function (it) { return !it.done; });
      rebuild();
      persist();
    });
    card.addEventListener('tb-swipe', function (e) {
      var d = e.detail || {};
      if (d.kind === 'del') removeById(d.nid);
    });
    input.addEventListener('pointerdown', function (e) { e.stopPropagation(); });
    listEl.addEventListener('pointerdown', function (e) { e.stopPropagation(); });

    function setOpen(next) {
      if (next === open) return;
      open = next;
      card.setAttribute('data-open', open ? '1' : '0');
      ball.setAttribute('data-active', open ? '1' : '0');
      card.setAttribute('data-side', side);
      if (open) {
        // 弹出方向跟吸附边走
        card.style.transformOrigin = side === 'right' ? '100% 55%' : '0% 55%';
        setTimeout(function () { input.focus(); }, 180);
      } else {
        input.blur();
      }
    }
    function onEscKey(e) {
      if (e.key === 'Escape' && open) setOpen(false);
    }
    function onDocDown(e) {
      if (!open) return;
      if (card.contains(e.target) || ball.contains(e.target)) return;
      setOpen(false);
    }
    window.addEventListener('keydown', onEscKey);
    document.addEventListener('pointerdown', onDocDown);

    /* ── 球的拖拽 + 吸附 ── */
    var grip = null;
    ball.addEventListener('pointerdown', function (e) {
      if (e.button !== 0 || grip) return;
      grip = {
        id: e.pointerId, x0: e.clientX, y0: e.clientY,
        bx: parseFloat(ball.style.left), by: parseFloat(ball.style.top),
        moved: false
      };
      try { ball.setPointerCapture(e.pointerId); } catch (err) {}
      e.preventDefault();
    });
    ball.addEventListener('pointermove', function (e) {
      var g = grip;
      if (!g || g.id !== e.pointerId) return;
      var dx = e.clientX - g.x0, dy = e.clientY - g.y0;
      if (!g.moved) {
        if (Math.abs(dx) < 10 && Math.abs(dy) < 10) return;   // HYST：可能只是点
        g.moved = true;
        pop = 0; applyPop();                    // 拖起来就收弹出，别两套位移打架
        ball.setAttribute('data-dragging', '1');
      }
      ball.style.left = (g.bx + dx) + 'px';
      ball.style.top = Math.min(window.innerHeight - 70, Math.max(56, g.by + dy)) + 'px';
    });
    ball.addEventListener('pointerup', function (e) {
      var g = grip;
      if (!g || g.id !== e.pointerId) return;
      grip = null;
      ball.removeAttribute('data-dragging');
      try { ball.releasePointerCapture(e.pointerId); } catch (err) {}
      if (!g.moved) { setOpen(!open); return; }               // 没拖：当点击
      var cx = parseFloat(ball.style.left) + W / 2;
      side = cx < window.innerWidth / 2 ? 'left' : 'right';
      var vh = window.innerHeight;
      topFrac = Math.min(0.9, Math.max(0.1, (parseFloat(ball.style.top) + 28) / vh));
      var from = parseFloat(ball.style.left);
      var target = side === 'right' ? window.innerWidth - SHOW : SHOW - W;
      spring(function (v) { ball.style.left = v + 'px'; }, from, target, 0, 0.3, 0.2);
      ball.setAttribute('data-side', side);
      persist();
    });
    ball.addEventListener('pointercancel', function () {
      if (!grip) return;
      grip = null;
      ball.removeAttribute('data-dragging');
      placeBall();
    });

    /* ── 热区弹出：球只露 18px 不好点，指针进 110px 半径就弹露 16px ──
       用 transform 平移，不碰 style.left —— 拖拽/吸附的位置系统完全不受影响。
       transform 在拖拽时也不清（拖拽改 left，两者叠加方向一致，视觉无跳变）。 */
    var pop = 0, popStop = null;
    function applyPop() {
      var dir = side === 'right' ? -1 : 1;    // 朝视口内弹
      ball.style.transform = 'translateX(' + (pop * dir * 16).toFixed(2) + 'px)';
    }
    function setPop(target) {
      if (Math.abs(pop - target) < 0.02) return;
      if (popStop) popStop();
      popStop = spring(function (v) { pop = v; applyPop(); }, pop, target, 0, 0.22, 0.35);
    }
    function onHotMove(e) {
      if (grip) return;                       // 拖拽中不抢
      var r = ball.getBoundingClientRect();
      var d = Math.hypot(e.clientX - (r.left + r.width / 2),
                         e.clientY - (r.top + r.height / 2));
      setPop(open || d < 110 ? 1 : 0);
    }
    window.addEventListener('pointermove', onHotMove);

    window.addEventListener('resize', placeBall);

    /* 旧实例清理：球/卡从 body 摘掉 + 摘掉全局监听，不摘就是泄漏+闹鬼 */
    self.destroy = function () {
      ball.remove();
      card.remove();
      window.removeEventListener('pointermove', onHotMove);
      window.removeEventListener('keydown', onEscKey);
      window.removeEventListener('resize', placeBall);
      document.removeEventListener('pointerdown', onDocDown);
    };

    placeBall();
    rebuild();
  }

  function boot() {
    document.querySelectorAll('.memo-root').forEach(function (r) {
      if (!r.__memoBound) mount(r);
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
  // 切身份时 memo_section 重建 holder —— 观察新根再挂
  new MutationObserver(boot).observe(document.body, { childList: true, subtree: true });
})();
