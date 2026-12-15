"""1:1 版目标光标 —— 从 components.html 的 iframe 反向注入父页面。

为什么必须走这条路：
Streamlit 只允许 JS 在 iframe 里跑，而光标要画在整页上、要读整页的鼠标事件。
同源 iframe 可以摸到 window.parent.document —— 于是把覆盖层直接建在父页面 body 里，
事件监听也挂在父 window 上。这不是"在 Streamlit 里跑 Vue"，是"借一个同源 iframe 当跳板"。

风险写在明处：
1. 依赖同源。Streamlit Cloud 的 components.html 用 srcdoc，通常同源；一旦上游加 sandbox
   去掉 allow-same-origin，这套会静默失效（所以失败时会自动退回系统光标）。
2. 依赖 Streamlit 的 iframe 实现。版本大改可能要跟着改。
3. iframe 每次重建都会重跑一次，靠固定 id 做幂等：已有就直接返回。

用法（app.py 里调一次）：
    from ui import cursor
    cursor.mount()
"""

from __future__ import annotations

import streamlit.components.v1 as components

# 组件参数，和原版 props 一一对应
CONFIG = {
    "targetSelector": "[data-cursor-label]",  # 我们的目标元素都带这个属性
    "cursorColor": "#E30613",                 # 设计里的红，和编号同色
    "spinDuration": 2.0,
    "hoverDuration": 0.2,
    "parallaxOn": True,
    "hideDefaultCursor": True,
    "size": 30,
    "cornerSize": 11,
    "thickness": 2,
    "padding": 6,
    "matchRadius": True,
    "dotSize": 3,
    "showLabel": True,
    "clickEffect": True,
}

_JS = r"""
<script>
(function () {
  var CONFIG = __CONFIG__;
  var doc, win;
  try {
    doc = window.parent.document;
    win = window.parent;
  } catch (e) {
    return;                                  // 跨域就安静退出，别让页面报错
  }
  if (doc.getElementById('tb-target-cursor')) return;   // 幂等：已经装过了

  var CORNERS = [0, 90, 180, 270];
  var HALF_PI = Math.PI / 2;

  var root = doc.createElement('div');
  root.id = 'tb-target-cursor';
  root.setAttribute('aria-hidden', 'true');
  root.style.cssText = 'position:fixed;inset:0;z-index:2147483647;pointer-events:none;opacity:0';
  var cornerEls = CORNERS.map(function () {
    var s = doc.createElement('span');
    s.style.cssText = 'position:absolute;top:0;left:0;box-sizing:border-box;border-style:solid;' +
      'border-color:' + CONFIG.cursorColor + ';border-width:0;transform-origin:0 0;will-change:transform';
    root.appendChild(s);
    return s;
  });
  var dot = doc.createElement('span');
  dot.style.cssText = 'position:absolute;top:0;left:0;border-radius:50%;background:' + CONFIG.cursorColor +
    ';will-change:transform';
  root.appendChild(dot);
  var label = doc.createElement('span');
  label.style.cssText = 'position:absolute;top:0;left:0;color:' + CONFIG.cursorColor +
    ';font:500 11px/1 ui-monospace,Consolas,monospace;letter-spacing:.12em;white-space:nowrap;' +
    'opacity:0;will-change:transform,opacity';
  root.appendChild(label);
  doc.body.appendChild(root);

  var styleEl = doc.createElement('style');
  styleEl.id = 'tb-target-cursor-style';
  doc.head.appendChild(styleEl);

  // ---- 弹簧：和原版同一套（半隐式欧拉，每帧分两步）
  function spring(s, goal, k, d, dt) {
    var h = dt / 2;
    for (var i = 0; i < 2; i++) {
      s.v += (k * (goal - s.x) - d * s.v) * h;
      s.x += s.v * h;
    }
  }
  function S() { return { x: 0, v: 0 }; }

  var pointer = { x: 0, y: 0, inside: false, seen: false, pressed: false };
  var centerX = S(), centerY = S(), halfW = S(), halfH = S(), radius = S(),
      turn = S(), lock = S(), press = S(), presence = S();
  var target = null, targetRadius = 0, quarter = 0, spinSpeed = 0;
  var raf = 0, last = 0, lastLabel = '', lastScope = null;

  var reduce = win.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function hideCursor() {
    var rule = CONFIG.hideDefaultCursor && pointer.inside
      ? 'html, html * { cursor: none !important; }' : '';
    if (styleEl.textContent !== rule) styleEl.textContent = rule;
  }

  function findTarget(x, y, el) {
    var node = el || doc.elementFromPoint(x, y);
    if (!node || !node.closest) return null;
    return node.closest(CONFIG.targetSelector);
  }

  function lockOn(next) {
    if (next === target) return;
    target = next;
    if (target) {
      quarter = Math.round(turn.x / HALF_PI);
      var cs = win.getComputedStyle(target);
      targetRadius = parseFloat(cs.borderTopLeftRadius) || 0;
      spinSpeed = 0;
    }
  }

  function frame(now) {
    raf = 0;
    var dt = last ? Math.min(0.05, (now - last) / 1000) : 1 / 60;
    last = now;

    if (target && !target.isConnected) lockOn(null);
    var rect = target ? target.getBoundingClientRect() : null;
    var locked = !!rect && pointer.inside;
    var w0 = 4.6 / Math.max(0.05, CONFIG.hoverDuration);
    var kSnap = w0 * w0, cSnap = 2 * 0.62 * w0;

    spring(presence, pointer.inside ? 1 : 0, 260, 32, dt);
    spring(lock, locked ? 1 : 0, kSnap, 2 * w0, dt);
    spring(press, pointer.pressed && CONFIG.clickEffect ? 1 : 0, 900, 40, dt);

    var goalX = pointer.x, goalY = pointer.y;
    var goalW = CONFIG.size / 2, goalH = CONFIG.size / 2;
    var goalR = Math.min(2, CONFIG.cornerSize / 4);

    if (locked) {
      var cx = rect.left + rect.width / 2, cy = rect.top + rect.height / 2;
      var lean = CONFIG.parallaxOn ? 0.08 : 0;
      goalX = cx + (pointer.x - cx) * lean;
      goalY = cy + (pointer.y - cy) * lean;
      var odd = Math.abs(quarter) % 2 === 1;
      var hw = rect.width / 2 + CONFIG.padding;
      var hh = rect.height / 2 + CONFIG.padding;
      goalW = odd ? hh : hw;
      goalH = odd ? hw : hh;
      goalR = CONFIG.matchRadius
        ? Math.min(targetRadius + Math.max(0, CONFIG.padding), CONFIG.cornerSize) : 0;
    }

    if (!pointer.seen) {
      centerX.x = goalX; centerY.x = goalY;
      halfW.x = goalW; halfH.x = goalH;
      pointer.seen = pointer.inside;
    }

    var follow = locked ? kSnap : 2200;
    var followC = locked ? cSnap : 2 * Math.sqrt(2200);
    spring(centerX, goalX, follow, followC, dt);
    spring(centerY, goalY, follow, followC, dt);
    spring(halfW, goalW, kSnap, cSnap, dt);
    spring(halfH, goalH, kSnap, cSnap, dt);
    spring(radius, goalR, kSnap, 2 * w0, dt);

    if (locked) {
      spring(turn, quarter * HALF_PI, kSnap, cSnap, dt);
    } else {
      var speed = CONFIG.spinDuration > 0 && !reduce ? (Math.PI * 2) / CONFIG.spinDuration : 0;
      spinSpeed += (speed - spinSpeed) * (1 - Math.exp(-dt * 3));
      turn.v = spinSpeed;
      turn.x += spinSpeed * dt;
    }

    var squeeze = 1 - press.x * 0.14;
    var cos = Math.cos(turn.x), sin = Math.sin(turn.x);
    var w = Math.max(0, halfW.x) * squeeze, h = Math.max(0, halfH.x) * squeeze;
    var local = [[-w, -h], [w, -h], [w, h], [-w, h]];
    var r = Math.max(0, Math.min(radius.x, CONFIG.cornerSize));
    var deg = (turn.x * 180) / Math.PI;
    var left = Infinity, top = Infinity, bottom = -Infinity;

    for (var i = 0; i < 4; i++) {
      var lx = local[i][0], ly = local[i][1];
      var px = centerX.x + lx * cos - ly * sin;
      var py = centerY.x + lx * sin + ly * cos;
      if (px < left) left = px;
      if (py < top) top = py;
      if (py > bottom) bottom = py;
      var el = cornerEls[i];
      el.style.transform = 'translate3d(' + px.toFixed(2) + 'px,' + py.toFixed(2) + 'px,0) rotate(' +
        (CORNERS[i] + deg).toFixed(2) + 'deg)';
      el.style.width = CONFIG.cornerSize + 'px';
      el.style.height = CONFIG.cornerSize + 'px';
      el.style.borderWidth = CONFIG.thickness + 'px 0 0 ' + CONFIG.thickness + 'px';
      el.style.borderTopLeftRadius = r.toFixed(2) + 'px';
    }

    var dotScale = 1 - press.x * 0.35;
    dot.style.transform = 'translate3d(' + pointer.x + 'px,' + pointer.y + 'px,0) translate(-50%,-50%) scale(' +
      dotScale.toFixed(3) + ')';
    dot.style.width = CONFIG.dotSize + 'px';
    dot.style.height = CONFIG.dotSize + 'px';

    var text = CONFIG.showLabel && target ? (target.getAttribute('data-cursor-label') || '') : '';
    if (text && text !== lastLabel) label.textContent = text;
    if (text) lastLabel = text;
    var shown = text ? Math.max(0, Math.min(1, lock.x)) : 0;
    // 原版标签在框上方；我们的节点上方就是区块编号，会撞，所以放框下方
    label.style.transform = 'translate3d(' + left.toFixed(2) + 'px,' + (bottom + 7).toFixed(2) +
      'px,0) translateY(' + ((1 - shown) * -4).toFixed(2) + 'px)';
    label.style.opacity = shown.toFixed(3);

    root.style.opacity = Math.max(0, Math.min(1, presence.x)).toFixed(3);

    var resting = !pointer.inside && presence.x < 0.002 && Math.abs(presence.v) < 0.002 &&
      Math.abs(lock.x) < 0.002 && Math.abs(press.x) < 0.002;
    var spinning = pointer.inside && !locked && spinSpeed > 0.0001;
    var moving = Math.abs(centerX.v) + Math.abs(centerY.v) + Math.abs(halfW.v) +
      Math.abs(halfH.v) + Math.abs(turn.v) > 0.01 ||
      Math.abs(goalX - centerX.x) + Math.abs(goalY - centerY.x) > 0.05 ||
      Math.abs(lock.v) + Math.abs(press.v) + Math.abs(presence.v) > 0.001;
    if (!resting && (spinning || moving || locked)) raf = win.requestAnimationFrame(frame);
    else last = 0;
  }

  function wake() { if (!raf) raf = win.requestAnimationFrame(frame); }

  function onMove(e) {
    if (e.pointerType && e.pointerType !== 'mouse') return;
    pointer.x = e.clientX;
    pointer.y = e.clientY;
    if (!pointer.inside) { pointer.inside = true; hideCursor(); }
    lockOn(findTarget(pointer.x, pointer.y, e.target));
    wake();
  }
  function onDown(e) {
    if (e.pointerType && e.pointerType !== 'mouse') return;
    pointer.pressed = true; wake();
  }
  function onUp() { pointer.pressed = false; wake(); }
  function onLeave() {
    pointer.inside = false; pointer.pressed = false;
    lockOn(null); hideCursor(); wake();
  }
  function onScroll() {
    if (!pointer.inside) return;
    lockOn(findTarget(pointer.x, pointer.y)); wake();
  }

  win.addEventListener('pointermove', onMove, { passive: true });
  win.addEventListener('pointerdown', onDown, { passive: true });
  win.addEventListener('pointerup', onUp, { passive: true });
  win.addEventListener('scroll', onScroll, { passive: true, capture: true });
  doc.documentElement.addEventListener('pointerleave', onLeave);
  win.addEventListener('blur', onLeave);
})();
</script>
"""


def mount() -> None:
    """在页面底部挂一次。高度 0，不占版面。"""
    import json

    html = _JS.replace("__CONFIG__", json.dumps(CONFIG))
    components.html(html, height=0, scrolling=False)
