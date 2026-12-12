/* 特效运行时 —— 挂在父页面上，按 data-fx 属性初始化。
 *
 * 为什么要有这一层而不是每个效果各自注入：
 * Streamlit 每次重渲染（切身份、切 tab、fragment 重跑）都会重建 DOM，
 * 一次性 querySelectorAll 绑上去的事件全丢。这里用 MutationObserver 持续扫描，
 * 元素进来就绑、离开就销毁，特效才算"活着"。
 *
 * 开关（比赛现场救命用）：
 *   ?fx=off          整站关掉
 *   prefers-reduced-motion  自动关掉指针类效果
 *   触摸设备（hover:none）   同样关掉指针类效果
 */
(function () {
  var doc, win;
  try { doc = window.parent.document; win = window.parent; } catch (e) { return; }
  if (win.__TB_FX__) return;                 // 幂等：重复注入直接退出
  win.__TB_FX__ = { version: 1, bound: 0 };

  var params;
  try { params = new URLSearchParams(win.location.search); } catch (e) { params = { get: function () { return null; } }; }
  var OFF = params.get('fx') === 'off';
  var reduce = win.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var finePointer = win.matchMedia('(hover: hover) and (pointer: fine)').matches;

  var registry = {};
  var live = [];                              // [{el, destroy}]

  function spring(s, goal, k, d, dt) {
    var h = dt / 2;
    for (var i = 0; i < 2; i++) { s.v += (k * (goal - s.x) - d * s.v) * h; s.x += s.v * h; }
  }

  /* ── magnet：元素被鼠标吸过去一点，离开回弹 ──────────────────────
     参数对齐 Vue Bits 的 Magnet：strength 决定拉力，radius 决定生效范围。
     只改 transform，不动布局，所以不影响链接点击。 */
  registry.magnet = function (el) {
    if (!finePointer || reduce) return null;

    var MAX = 7, STRENGTH = 0.22, RADIUS = 150;
    var cur = { x: 0, v: 0 }, curY = { x: 0, v: 0 };
    var goal = { x: 0, y: 0 };
    var raf = 0, last = 0;

    function onMove(e) {
      var r = el.getBoundingClientRect();
      var cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      var dx = e.clientX - cx, dy = e.clientY - cy;
      var near = Math.abs(dx) < r.width / 2 + RADIUS && Math.abs(dy) < r.height / 2 + RADIUS;
      var dist = Math.sqrt(dx * dx + dy * dy);
      if (near && dist < r.width / 2 + RADIUS) {
        goal.x = Math.max(-MAX, Math.min(MAX, dx * STRENGTH));
        goal.y = Math.max(-MAX, Math.min(MAX, dy * STRENGTH));
      } else {
        goal.x = 0; goal.y = 0;
      }
      wake();
    }

    function frame(now) {
      raf = 0;
      var dt = last ? Math.min(0.05, (now - last) / 1000) : 1 / 60;
      last = now;
      spring(cur, goal.x, 380, 28, dt);
      spring(curY, goal.y, 380, 28, dt);
      el.style.transform = 'translate3d(' + cur.x.toFixed(2) + 'px,' + curY.x.toFixed(2) + 'px,0)';
      var rest = Math.abs(cur.x) < 0.08 && Math.abs(curY.x) < 0.08 &&
        Math.abs(goal.x) < 0.08 && Math.abs(goal.y) < 0.08;
      if (rest) { el.style.transform = ''; last = 0; return; }
      raf = win.requestAnimationFrame(frame);
    }

    function wake() { if (!raf) raf = win.requestAnimationFrame(frame); }

    win.addEventListener('pointermove', onMove, { passive: true });
    win.addEventListener('pointerleave', function () { goal.x = 0; goal.y = 0; wake(); });

    return function destroy() {
      win.removeEventListener('pointermove', onMove);
      if (raf) win.cancelAnimationFrame(raf);
      el.style.transform = '';
    };
  };

  /* ── countup：数字从 0 滚到目标值 ──────────────────────────────
     只认 data-to，不手填；JS 没跑起来时页面显示的是服务端渲染的原值，
     所以关掉特效不会让数字变成 0 —— 这是刻意的降级。 */
  registry.countup = function (el) {
    var to = parseFloat(el.getAttribute('data-to'));
    if (isNaN(to)) return null;
    var dur = parseFloat(el.getAttribute('data-dur') || '900');

    if (reduce || OFF) return null;

    var io = new win.IntersectionObserver(function (entries) {
      if (!entries[0].isIntersecting) return;
      io.disconnect();
      var t0 = null;
      function step(now) {
        if (t0 === null) t0 = now;
        var p = Math.min(1, (now - t0) / dur);
        var eased = 1 - Math.pow(1 - p, 3);
        el.textContent = String(Math.round(to * eased));
        if (p < 1) win.requestAnimationFrame(step);
      }
      win.requestAnimationFrame(step);
    }, { threshold: 0.4 });
    io.observe(el);

    return function destroy() { io.disconnect(); };
  };

  /* ── spark：点击处炸出一圈短线 ────────────────────────────────
     为什么不需要给每个按钮打标记：Streamlit 的按钮是服务端渲染的，
     加属性要改 Python；这里直接按 testid 前缀认，任何 button 都覆盖。
     线段是 DOM 元素，450ms 后自动移除，不留垃圾。 */
  var sparkLayer = null;
  registry.spark = function (el) {
    if (reduce || OFF) return null;

    function burst(x, y) {
      if (!sparkLayer || !sparkLayer.isConnected) {
        sparkLayer = doc.createElement('div');
        sparkLayer.id = 'tb-spark-layer';
        sparkLayer.style.cssText = 'position:fixed;inset:0;pointer-events:none;z-index:2147483640';
        doc.body.appendChild(sparkLayer);
      }
      for (var i = 0; i < 8; i++) {
        var a = (Math.PI * 2 * i) / 8 + Math.random() * 0.4;
        var len = 7 + Math.random() * 7;
        var s = doc.createElement('span');
        s.style.cssText = 'position:absolute;left:0;top:0;width:1.5px;height:' + len.toFixed(1) + 'px;' +
          'background:#E30613;transform-origin:center bottom;will-change:transform,opacity';
        s.style.transform = 'translate3d(' + x + 'px,' + y + 'px,0) rotate(' + (a * 180 / Math.PI).toFixed(1) + 'deg) translateY(-4px)';
        sparkLayer.appendChild(s);
        (function (node, angle) {
          var t0 = null;
          function step(now) {
            if (t0 === null) t0 = now;
            var p = Math.min(1, (now - t0) / 420);
            var e = 1 - Math.pow(1 - p, 2);
            var r = 12 + 16 * e;
            node.style.transform = 'translate3d(' + (x + Math.cos(angle) * r) + 'px,' +
              (y + Math.sin(angle) * r) + 'px,0) rotate(' + (angle * 180 / Math.PI).toFixed(1) + 'deg)';
            node.style.opacity = String(1 - p);
            if (p < 1) win.requestAnimationFrame(step); else node.remove();
          }
          win.requestAnimationFrame(step);
        })(s, a);
      }
    }

    function onDown(e) { burst(e.clientX, e.clientY); }
    el.addEventListener('pointerdown', onDown, { passive: true });
    return function destroy() { el.removeEventListener('pointerdown', onDown); };
  };

  /* ── 绑定 / 解绑 ─────────────────────────────────────────────── */
  function bindAll() {
    // 只给主按钮点火花：secondary 和工具栏图标按钮不该炸
    var els = doc.querySelectorAll(
      '[data-fx], button[data-testid="stBaseButton-primary"], button[data-testid="stBaseButton-primaryFormSubmit"]');
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (el.__tbFxBound) continue;
      var name = el.getAttribute('data-fx') ||
        (el.tagName === 'BUTTON' ? 'spark' : '');
      var factory = registry[name];
      if (!factory) continue;
      var destroy = factory(el);
      el.__tbFxBound = true;
      live.push({ el: el, destroy: destroy });
      win.__TB_FX__.bound++;
    }
    // 已经被移出文档的元素，解绑，避免越积越多
    for (var j = live.length - 1; j >= 0; j--) {
      if (live[j].el.isConnected) continue;
      if (live[j].destroy) live[j].destroy();
      live.splice(j, 1);
    }
  }

  if (OFF) {
    win.__TB_FX__.off = true;
    return;
  }

  bindAll();
  new win.MutationObserver(bindAll).observe(doc.body, { childList: true, subtree: true });
})();
