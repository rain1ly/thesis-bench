/* 特效层 —— 原生页面版。
 *
 * 和 Streamlit 版最大的区别只有一句：**这里不需要借 iframe 越权**。
 * 页面的 document 就是我们自己的，于是：
 *   · 不用 window.parent 跳板，不依赖同源，不存在「上游加个 sandbox 就静默失效」
 *   · 不用 MutationObserver 硬追框架重渲染（NiceGUI 是长连接 + 局部更新，元素不整体重建）
 *   · 控件是我们自己写的，可以直接给按钮加 data-fx 属性，不用按 testid 猜
 *
 * 五个效果：cursor（四角准星）/ magnet / countup / spark / rise（滚动入场）
 * 全部只改 transform 与 opacity；全部只用 requestAnimationFrame 的时间戳。
 */
(function () {
  if (window.__TB_FX__) return;
  window.__TB_FX__ = { version: 1 };

  var win = window;
  var doc = document;
  var reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  var fine = matchMedia('(hover: hover) and (pointer: fine)').matches;

  /* ── 弹簧：半隐式欧拉，分两步算，dt 大时不炸 ─────────────────── */
  function spring(s, goal, k, d, dt) {
    var h = dt / 2;
    for (var i = 0; i < 2; i++) { s.v += (k * (goal - s.x) - d * s.v) * h; s.x += s.v * h; }
  }

  /* ── 1. 目标光标 ──────────────────────────────────────────────
     原版是四角准星跟鼠标、锁定目标时收缩吸附、漫游时旋转。
     这里保留全部物理，砍掉 mix-blend-mode（纸底黑字会翻色）。 */
  function mountCursor() {
    if (!fine || reduce) return 0;
    var style = document.createElement('style');
    style.textContent =
      'html.cur-on, html.cur-on *:not(input):not(textarea):not(select) { cursor: none !important; }';
    document.head.appendChild(style);

    var root = document.createElement('div');
    root.id = 'tb-cursor';
    for (var i = 0; i < 4; i++) {
      var c = document.createElement('span');
      c.className = 'c';
      c.style.width = '11px'; c.style.height = '11px';
      c.style.borderWidth = '2px 0 0 2px';
      root.appendChild(c);
    }
    var dot = document.createElement('span');
    dot.className = 'dot';
    dot.style.width = '3px'; dot.style.height = '3px';
    root.appendChild(dot);
    var lbl = document.createElement('span');
    lbl.className = 'lbl';
    root.appendChild(lbl);
    document.body.appendChild(root);

    var corners = root.querySelectorAll('.c');
    var ANG = [0, 90, 180, 270], HALF = Math.PI / 2;
    var p = { x: 0, y: 0, inside: false, seen: false, pressed: false };
    var cx = { x: 0, v: 0 }, cy = { x: 0, v: 0 };
    var hw = { x: 0, v: 0 }, hh = { x: 0, v: 0 };
    var turn = { x: 0, v: 0 }, lock = { x: 0, v: 0 }, press = { x: 0, v: 0 };
    var presence = { x: 0, v: 0 };
    var target = null, quarter = 0, spin = 0, raf = 0, last = 0, labelText = '';
    var SIZE = 30, PAD = 6, CORNER = 11;

    var scope = document.documentElement;
    var raf2;

    function onMove(e) {
      p.x = e.clientX; p.y = e.clientY;
      if (!p.inside) {
        p.inside = true;
        document.documentElement.classList.add('cur-on');
      }
      /* 准星锁定：[data-cursor-label] 会顺带显示一行小字，
         [data-cursor-snap] 只把四个角括号收到元素边框上（按钮用这个，
         文字标签跟按钮自己的字重复）。 */
      var node = e.target && e.target.closest
        ? e.target.closest('[data-cursor-label],[data-cursor-snap]')
        : null;
      if (node !== target) {
        target = node;
        if (target) { quarter = Math.round(turn.x / HALF); spin = 0; }
      }
      wake();
    }
    function onDown() { p.pressed = true; wake(); }
    function onUp() { p.pressed = false; wake(); }
    function onLeave() {
      p.inside = false; p.pressed = false; target = null;
      document.documentElement.classList.remove('cur-on');
      wake();
    }

    function frame(now) {
      raf = 0;
      var dt = last ? Math.min(0.05, (now - last) / 1000) : 1 / 60;
      last = now;

      var rect = target ? target.getBoundingClientRect() : null;
      var locked = !!rect;
      var snapW = 4.6 / 0.2, snapK = snapW * snapW, snapC = 2 * 0.62 * snapW;

      spring(presence, p.inside ? 1 : 0, 260, 32, dt);
      spring(lock, locked ? 1 : 0, snapK, 2 * snapW, dt);
      spring(press, p.pressed ? 1 : 0, 900, 40, dt);

      var gx = p.x, gy = p.y, gw = SIZE / 2, gh = SIZE / 2;
      if (locked) {
        var mx = rect.left + rect.width / 2, my = rect.top + rect.height / 2;
        gx = mx + (p.x - mx) * 0.08;
        gy = my + (p.y - my) * 0.08;
        var odd = Math.abs(quarter) % 2 === 1;
        var w2 = rect.width / 2 + PAD, h2 = rect.height / 2 + PAD;
        gw = odd ? h2 : w2; gh = odd ? w2 : h2;
      }
      if (!p.seen) { cx.x = gx; cy.x = gy; hw.x = gw; hh.x = gh; p.seen = p.inside; }

      var fk = locked ? snapK : 2200, fc = locked ? snapC : 2 * Math.sqrt(2200);
      spring(cx, gx, fk, fc, dt);
      spring(cy, gy, fk, fc, dt);
      spring(hw, gw, snapK, snapC, dt);
      spring(hh, gh, snapK, snapC, dt);

      if (locked) spring(turn, quarter * HALF, snapK, snapC, dt);
      else { var sp = (Math.PI * 2) / 2; spin += (sp - spin) * (1 - Math.exp(-dt * 3)); turn.x += spin * dt; }

      var sq = 1 - press.x * 0.14;
      var w = Math.max(0, hw.x) * sq, h = Math.max(0, hh.x) * sq;
      var cos = Math.cos(turn.x), sin = Math.sin(turn.x);
      var local = [[-w, -h], [w, -h], [w, h], [-w, h]];
      var left = Infinity, top = Infinity, bottom = -Infinity;
      for (var i = 0; i < 4; i++) {
        var lx = local[i][0], ly = local[i][1];
        var X = cx.x + lx * cos - ly * sin;
        var Y = cy.x + lx * sin + ly * cos;
        if (X < left) left = X;
        if (Y < top) top = Y;
        if (Y > bottom) bottom = Y;
        corners[i].style.transform = 'translate3d(' + X.toFixed(2) + 'px,' + Y.toFixed(2) + 'px,0) rotate(' +
          (ANG[i] + turn.x * 180 / Math.PI).toFixed(2) + 'deg)';
        corners[i].style.width = CORNER + 'px';
        corners[i].style.height = CORNER + 'px';
      }
      dot.style.transform = 'translate3d(' + p.x + 'px,' + p.y + 'px,0) translate(-50%,-50%) scale(' +
        (1 - press.x * 0.35).toFixed(3) + ')';

      var text = target ? (target.getAttribute('data-cursor-label') || '') : '';
      if (text !== labelText) { lbl.textContent = text; labelText = text; }
      lbl.style.transform = 'translate3d(' + left.toFixed(2) + 'px,' + (bottom + 12).toFixed(2) +
        'px,0) translateY(' + ((1 - Math.min(1, Math.max(0, lock.x))) * -4).toFixed(2) + 'px)';
      lbl.style.opacity = (text ? Math.max(0, Math.min(1, lock.x)) : 0).toFixed(3);
      root.style.opacity = Math.max(0, Math.min(1, presence.x)).toFixed(3);

      var moving = Math.abs(cx.v) + Math.abs(cy.v) + Math.abs(hw.v) + Math.abs(hh.v) + Math.abs(turn.v) > 0.01 ||
        Math.abs(lock.v) + Math.abs(press.v) + Math.abs(presence.v) > 0.001 ||
        Math.abs(lock.x) > 0.002 || (p.inside && (spin > 0.0001 || !locked));
      if (moving || p.inside) raf = requestAnimationFrame(frame);
      else last = 0;
    }
    function wake() { if (!raf) raf = requestAnimationFrame(frame); }

    window.addEventListener('pointermove', onMove, { passive: true });
    window.addEventListener('pointerdown', onDown, { passive: true });
    window.addEventListener('pointerup', onUp, { passive: true });
    document.addEventListener('pointerleave', onLeave);
    window.addEventListener('blur', onLeave);
    return 1;
  }

  /* ── 2. magnet：被鼠标吸一点，离开回弹 ───────────────────────── */
  function mountMagnet(el) {
    if (!fine || reduce) return;
    var MAX = 7, STRENGTH = 0.22, RADIUS = 150;
    var cur = { x: 0, v: 0 }, curY = { x: 0, v: 0 }, goal = { x: 0, y: 0 };
    var raf = 0, last = 0;
    function move(e) {
      var r = el.getBoundingClientRect();
      var dx = e.clientX - (r.left + r.width / 2);
      var dy = e.clientY - (r.top + r.height / 2);
      if (Math.abs(dx) < r.width / 2 + RADIUS && Math.abs(dy) < r.height / 2 + RADIUS) {
        goal.x = Math.max(-MAX, Math.min(MAX, dx * STRENGTH));
        goal.y = Math.max(-MAX, Math.min(MAX, dy * STRENGTH));
      } else { goal.x = 0; goal.y = 0; }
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
      raf = requestAnimationFrame(frame);
    }
    function wake() { if (!raf) raf = requestAnimationFrame(frame); }
    el.addEventListener('pointermove', move, { passive: true });
    el.addEventListener('pointerleave', function () { goal.x = 0; goal.y = 0; wake(); }, { passive: true });
  }

  /* ── 3. countup：数字滚动。只认 rAF 时间戳 ──────────────────── */
  function mountCount(el) {
    var to = parseInt(el.getAttribute('data-to') || el.textContent, 10) || 0;
    if (reduce) { el.textContent = String(to); return; }
    var dur = 900, t0 = null;
    function step(now) {
      if (t0 === null) t0 = now;
      var q = Math.min(1, (now - t0) / dur);
      var e = 1 - Math.pow(1 - q, 3);
      el.textContent = String(Math.round(to * e));
      if (q < 1) requestAnimationFrame(step);
    }
    el.textContent = '0';
    requestAnimationFrame(step);
  }

  /* ── 4. spark：点击爆一簇短线 ────────────────────────────────── */
  var layer = null;
  function burst(x, y) {
    if (document.documentElement.classList.contains('tb-lowfx')) return;   // 低动效：火花关
    if (!layer || !layer.isConnected) {
      layer = document.createElement('div');
      layer.style.cssText = 'position:fixed;inset:0;pointer-events:none;z-index:2147483640';
      document.body.appendChild(layer);
    }
    for (var i = 0; i < 8; i++) {
      var a = (Math.PI * 2 * i) / 8 + Math.random() * 0.4;
      var s = document.createElement('span');
      s.style.cssText = 'position:absolute;left:0;top:0;width:1.5px;height:' + (7 + Math.random() * 7).toFixed(1) +
        'px;background:#E30613;transform-origin:center bottom;will-change:transform,opacity';
      layer.appendChild(s);
      (function (node, angle) {
        var t0 = null;
        function step(now) {
          if (t0 === null) t0 = now;
          var q = Math.min(1, (now - t0) / 420);
          var e = 1 - Math.pow(1 - q, 2);
          var r = 12 + 16 * e;
          node.style.transform = 'translate3d(' + (x + Math.cos(angle) * r).toFixed(1) + 'px,' +
            (y + Math.sin(angle) * r).toFixed(1) + 'px,0) rotate(' + (angle * 180 / Math.PI).toFixed(1) + 'deg)';
          node.style.opacity = String(1 - q);
          if (q < 1) requestAnimationFrame(step); else node.remove();
        }
        requestAnimationFrame(step);
      })(s, a);
    }
  }
  function mountSpark(el) {
    el.addEventListener('pointerdown', function (e) { burst(e.clientX, e.clientY); }, { passive: true });
  }

  /* ── 5. rise：进入视口后上浮，真 once（CSS 版做不到）────────── */
  function mountRise() {
    var els = document.querySelectorAll('.rise:not(.in)');
    if (!('IntersectionObserver' in window) || reduce) {
      for (var i = 0; i < els.length; i++) els[i].classList.add('in');
      return;
    }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target); }
      });
    }, { rootMargin: '0px 0px -12% 0px', threshold: 0.08 });
    for (var j = 0; j < els.length; j++) io.observe(els[j]);
  }

  /* ── 6. 导航：LineSidebar 的横向变体 ──────────────────────────
     组件原本是竖排：左边一段标尺线，长度随距离变化；悬停项右移变红，
     邻居按距离衰减。这里把标尺线转 90°（竖向刻度），其余照搬：
       · --d = 该项到鼠标所在项的相对距离（0…1），写进 CSS 算刻度高度
       · .near / .on 分别表示"邻近项"与"当前区块"（滚动联动）
     不做距离衰减的近似（只做"除自己以外都淡"）：组件里那条长度曲线
     是它的辨识度所在，近似就没味道了。 */
  /* ── 6. 导航 ────────────────────────────────────────────────────
     两条不同形态的导航，两套驱动：
       · .railnav（宽屏左侧竖栏）= 实验台 03 的原样移植：
         按「指针 Y 到该行中心 Y」的距离做 smooth 衰减（RADIUS 76px），
         行平移 0→26px、标尺线 26→70px、名称颜色黑→红插值、字重 600→700。
       · .tb-nav.lsnav（窄屏顶栏）= 横向变体：按索引距离写 --d，CSS 算刻度高度。
     两者共用滚动联动（点亮 .on）。 */
  function mix(a, b, t) {
    function hex(v) { return [1, 3, 5].map(function (i) { return parseInt(v.substr(i, 2), 16); }); }
    var A = hex(a), B = hex(b);
    return 'rgb(' + A.map(function (v, i) { return Math.round(v + (B[i] - v) * t); }).join(',') + ')';
  }

  function mountRail() {
    var nav = document.querySelector('.railnav');
    if (!nav || nav.getAttribute('data-fx-rail') === '1') return;
    nav.setAttribute('data-fx-rail', '1');

    var list = nav.querySelector('.rail-list');
    if (!list) return;
    var items = [].slice.call(list.querySelectorAll('.rail-item'));
    if (!items.length) return;

    /* 参数取自组件 props：smoothing 100ms / falloff smooth。
       proximityRadius 组件默认 100，但这里行距从 42px 拉到了 82px（一把尺子），
       100 时相邻项的 proximity 只剩 0.18 → smooth 后 0.09，等于不响应。
       130 时相邻项约 0.32：看得出梯度，又不至于整列都在动。 */
    var RADIUS = 130, TAU = 0.1;
    var current = items.map(function () { return 0; });
    var target = items.map(function () { return 0; });
    var active = 0, raf = 0, last = 0;
    var reduce = win.matchMedia && win.matchMedia('(prefers-reduced-motion: reduce)').matches;

    function smooth(p) { return p * p * (3 - 2 * p); }
    function write(i, v) { items[i].style.setProperty('--effect', v.toFixed(4)); }

    /* ── 弧：一条鼓向右侧的曲线，最突点 = 03 写作台 ──────────────────
       可调参数（改完重启 run.bat 生效）：
         BULGE          弧高 px（正值向右凸，越大越弯）
         BUMP           叠在 BULGE 上的局部鼓包
         CURVE          'arc' = 圆弧（当前）｜'bell' = 钟形，(1-t²)²
         CURVE_P        仅 bell 用：2 = 标准；1.5 更窄更鼓；3 更平缓
         APEX_SEC       最突点落在哪一项（按 data-sec 找，不写死下标）
         ARC_OVER_PAGE  true = 弧铺满整根竖栏（刻度也铺满整页）；false = 只跨 5 项
         TICK_GAIN      小刻度满 proximity 时的伸长比例（长刻度是 +35%）
         TICK_RADIUS    小刻度的响应半径（长刻度是 130）
         MAJOR_EVERY    每几格一根大刻度（4 = 小/小/小/大，跟钢尺的 1mm / 5mm 一样）
         TICK_TILT      刻度倾斜：0 = 全部水平（当前）；0.8 = 垂直于弧；1 = 严格垂直
       BULGE + BUMP 上限 56：弧把长刻度整体往右推，推到头就是编号。
       theme.css 的 --arc-room 46px 就是给它让出来的呼吸位（另加 --marker-length 64px）。
       要更大必须同步加大 --arc-room 与 --marker-length（竖栏宽度也跟着变）。
       长刻度也吃同一个 --arc-x，否则弧会在每个菜单项处「断掉」。 */
    var BULGE = 28;        // 页级大弧的弧高：整根竖栏慢慢鼓起的那一点点
    var BUMP = 16;         // 局部鼓包：只在 5 项之间叠加，让 03 明显是最突点
    var CURVE_P = 2;
    var APEX_SEC = 'sec-writing';
    var ARC_OVER_PAGE = true;
    var TICK_GAIN = 0.35;
    var TICK_RADIUS = 70;        // 小刻度的响应半径，比长刻度（130）小而集中
    var MAJOR_EVERY = 4;         // 每 3 根小刻度插 1 根大刻度
    var TICK_TILT = 0;           // 0 = 刻度全部水平（当前口径）；>0 见 tilt()

    /* 伸长比例写回 CSS：这两个值原先只写在 theme.css 里，JS 这边改了不生效 */
    nav.style.setProperty('--tick-gain', TICK_GAIN.toFixed(2));
    nav.style.setProperty('--tick-gain-major', (TICK_GAIN * 1.45).toFixed(2));

    var arcApex = 0, arcUp = 1, arcDown = 1, itemFirst = 0, itemLast = 1;
    var itemY = [];
    var tickNodes = [];          // [{ el, y }]
    var tickCur = [], tickTgt = [];

    /* 两条曲线叠加：
         ① 页级（BULGE）：横跨整根竖栏的大弧，决定「铺满整页」的走向；
         ② 局部（BUMP）：只在首末两项之间生效的小鼓包，让 03 明显比 01/05 突出。
       只留 ① 的话，5 个菜单项挤在弧顶附近，彼此只差一两个像素，看不出最突点；
       只留 ② 的话，弧又出不了这 5 项。叠加起来才同时满足两件事。

       CURVE = 'arc' 圆弧：x(d) = amp - (R - √(R²-d²))，R = (h²+amp²)/(2·amp)。
         这就是一段真的圆：曲率处处相同，越到顶点越平，跟圆规画出来的一样。
         两层各是一段圆弧 —— 顶点附近由 BUMP 那段小圆（R≈850）定曲率，
         往外由页级那段大圆（R≈2100）接手，看起来是一条连续的大弧。
       CURVE = 'bell' 钟形 (1-t²)²：顶点更集中、中段更陡（上一版）。
       两层都是 0 斜率收尾的圆弧这里做不到（圆弧到端点斜率不为零），
       所以 01/05 处有一点斜率突变；但比原版 1-t² 的拐点轻得多。 */
    var CURVE = 'arc';     // 'arc' = 圆弧（当前）｜'bell' = 钟形
    var BULGE = 44;        // 页级圆弧的弧高：整根竖栏那一段大圆的弦高
    var BUMP = 8;          // 局部圆弧：叠在大圆上的一小段，给 03 再加一点
    var CURVE_P = 2;       // 仅 'bell' 用：2 标准，1.5 更窄更鼓
    var APEX_SEC = 'sec-writing';
    var ARC_OVER_PAGE = true;
    var TICK_GAIN = 0.35;
    var TICK_RADIUS = 70;        // 小刻度的响应半径，比长刻度（130）小而集中
    var MAJOR_EVERY = 4;         // 每 3 根小刻度插 1 根大刻度
    var TICK_TILT = 0;           // 0 = 刻度全部水平（当前口径）；>0 见 tilt()

    /* 伸长比例写回 CSS：这两个值原先只写在 theme.css 里，JS 这边改了不生效 */
    nav.style.setProperty('--tick-gain', TICK_GAIN.toFixed(2));
    nav.style.setProperty('--tick-gain-major', (TICK_GAIN * 1.45).toFixed(2));

    var arcApex = 0, arcUp = 1, arcDown = 1, itemFirst = 0, itemLast = 1;
    var itemY = [];
    var tickNodes = [];          // [{ el, y }]
    var tickCur = [], tickTgt = [];

    /* 钟形（备用）：f(0)=1、f(1)=0 且两端斜率为 0 */
    function shape(t) {
      t = Math.max(0, Math.min(1, t));
      var q = 1 - Math.pow(t, CURVE_P);
      return q * q;
    }

    /* 圆弧：一段半径 R 的圆，纵跨 2·span、横跨 amp。
       R 由「弦高 amp + 半弦 span」定：R = (span² + amp²) / (2·amp)。
       amp = 0 时退化成直线（R 会算成无穷，直接返回 0）。 */
    function circ(d, span, amp) {
      if (!(amp > 0) || !(span > 0)) return 0;
      var h = span, R = (h * h + amp * amp) / (2 * amp);
      var dd = Math.min(d, h);
      return amp - (R - Math.sqrt(Math.max(0, R * R - dd * dd)));
    }

    function sag(y) {
      var d = Math.abs(y - arcApex);
      var pageSpan = y < arcApex ? arcUp : arcDown;
      var itemSpan = Math.max(1, y < arcApex ? arcApex - itemFirst : itemLast - arcApex);
      if (CURVE === 'arc') {
        return circ(d, pageSpan, BULGE) + circ(d, itemSpan, BUMP);
      }
      return BULGE * shape(d / pageSpan) + BUMP * shape(d / itemSpan);
    }

    /* 刻度的倾角 —— 现在关着（TICK_TILT = 0，全区水平）。
       留着是因为它是「弧看起来自然」的另一半：横线按曲线平移时右端会拼成
       锯齿台阶，倾斜之后才像一条被压弯的尺子。想试把 TICK_TILT 调到 0.8。
       g = dx/dy 是弧的斜率，刻度取它的法线方向，所以角度带负号。 */
    function tilt(y) {
      if (!TICK_TILT) return 0;
      var h = 8;
      var g = (sag(y + h) - sag(y - h)) / (2 * h);
      var a = -Math.atan(g) * 180 / Math.PI * TICK_TILT;
      return Math.max(-16, Math.min(16, a));         // 画面上限，超了像喝醉
    }

    function layoutTicks() {
      if (nav.offsetParent === null) return;       // 窄屏竖栏隐藏时不用算

      [].slice.call(list.querySelectorAll('.rail-tick')).forEach(function (t) { t.remove(); });
      tickNodes = []; tickCur = []; tickTgt = [];

      /* zoom 坐标系换算：gBCR 量到的是「视觉像素」（CSS px × 有效缩放），而写回的
         top/left/--arc-x 是 CSS px（渲染时再乘 zoom）。不除回去小刻度就会双重
         放大、整体漂移；大刻度（rl-marker）挂在条目上用百分比定位，所以没事。
         有效缩放 = 视觉宽 / 布局宽（getComputedStyle().zoom 只反映元素自身的
         zoom 属性，祖先 zoom 不算数 —— 第一次修复就栽在这）。zoom=1 时恒等。 */
      var zr = nav.getBoundingClientRect();
      var z = nav.offsetWidth > 0 ? zr.width / nav.offsetWidth : 1;
      function mv(r) {
        return { top: r.top / z, bottom: r.bottom / z,
                 left: r.left / z, right: r.right / z,
                 width: r.width / z, height: r.height / z };
      }

      var lr = mv(list.getBoundingClientRect());
      var boxes = items.map(function (li) { return mv(li.getBoundingClientRect()); });
      itemY = boxes.map(function (b) { return b.top - lr.top + b.height / 2; });
      var c0 = itemY[0], cN = itemY[itemY.length - 1];

      // 最突点：按 data-sec 找那一项；找不到就退回竖直中线
      var apexIdx = items.findIndex(function (li) { return li.getAttribute('data-sec') === APEX_SEC; });
      arcApex = apexIdx >= 0 ? itemY[apexIdx] : (c0 + cN) / 2;

      /* 弧的量程：铺满竖栏时用竖栏的上下边界（留 8px 不贴边），
         否则退回「只在 5 项之间」。分段量程让最突点两侧都严格归零。 */
      var railEl = nav.closest('.rail');
      var rr = mv((railEl || nav).getBoundingClientRect());
      var topLimit = ARC_OVER_PAGE ? rr.top - lr.top + 8 : c0;
      var botLimit = ARC_OVER_PAGE ? rr.bottom - lr.top - 8 : cN;
      arcUp = Math.max(1, arcApex - topLimit);
      arcDown = Math.max(1, botLimit - arcApex);
      itemFirst = c0;
      itemLast = cN;

      // 长刻度跟着弧走（正数 = 向右凸），并且转成垂直于弧的方向
      items.forEach(function (li, i) {
        li.style.setProperty('--arc-x', sag(itemY[i]).toFixed(2) + 'px');
        li.style.setProperty('--arc-angle', tilt(itemY[i]).toFixed(2) + 'deg');
      });

      var ml = parseFloat(getComputedStyle(nav).getPropertyValue('--marker-length')) || 66;
      var step = (cN - c0) / Math.max(1, (items.length - 1) * 4);   // 每格切 4 段 = 3 根短刻度
      /* 网格从首项中心起算，向上下铺满整根竖栏。
         用格号 k 乘出来、而不是 y += step 累加：铺满整页要几十格，
         累加几十次之后浮点误差会让「每 4 格一根大刻度」错位一格。 */
      var kStart = -Math.floor((c0 - topLimit) / step + 1e-6);
      var kEnd = Math.floor((botLimit - c0) / step + 1e-6);
      for (var k = kStart; k <= kEnd; k++) {
        var y = c0 + k * step;
        if (y < topLimit - 0.01 || y > botLimit + 0.01) continue;
        var onItem = itemY.some(function (c) { return Math.abs(c - y) < 1; });
        if (onItem) continue;                                      // 长刻度已经在那儿了
        // 大刻度：每 MAJOR_EVERY 格一根。项心本来就压在 0/4/8… 格上，
        // 所以延长出去的两边自然就是「小 小 小 大」的疏密，和菜单项那一截连贯。
        var major = ((k % MAJOR_EVERY) + MAJOR_EVERY) % MAJOR_EVERY === 0;
        var t = doc.createElement('span');
        t.className = major ? 'rail-tick major' : 'rail-tick';
        t.style.top = (y - 0.5).toFixed(2) + 'px';                 // 1px 线，减半像素对正
        t.style.left = (-ml + sag(y)).toFixed(2) + 'px';
        t.style.setProperty('--tick-angle', tilt(y).toFixed(2) + 'deg');
        list.appendChild(t);
        tickNodes.push({ el: t, y: y });
        tickCur.push(0);
        tickTgt.push(0);
      }
    }

    var relayout = 0;
    function queueLayout() {
      if (relayout) return;
      relayout = win.requestAnimationFrame(function () { relayout = 0; layoutTicks(); });
    }
    win.addEventListener('resize', queueLayout, { passive: true });
    if (doc.fonts && doc.fonts.ready) doc.fonts.ready.then(queueLayout, queueLayout);
    layoutTicks();

    function frame(now) {
      raf = 0;
      var dt = Math.min((now - last) / 1000, 0.05);
      last = now;
      var k = 1 - Math.exp(-dt / TAU);
      var moving = false;
      items.forEach(function (li, i) {
        var t = Math.max(target[i], i === active ? 1 : 0);
        var next = current[i] + (t - current[i]) * k;
        var settled = Math.abs(t - next) < 0.0015;
        current[i] = settled ? t : next;
        write(i, current[i]);
        if (!settled) moving = true;
      });
      for (var j = 0; j < tickNodes.length; j++) {
        var goal = tickTgt[j];
        var got = tickCur[j] + (goal - tickCur[j]) * k;
        var done = Math.abs(goal - got) < 0.0015;
        tickCur[j] = done ? goal : got;
        tickNodes[j].el.style.setProperty('--effect', tickCur[j].toFixed(4));
        if (!done) moving = true;
      }
      if (moving && !reduce) raf = win.requestAnimationFrame(frame);
    }

    function start() {
      if (reduce) {                       // 减少动效：直接落位，不做平滑
        items.forEach(function (li, i) {
          current[i] = Math.max(target[i], i === active ? 1 : 0);
          write(i, current[i]);
        });
        for (var j = 0; j < tickNodes.length; j++) {
          tickCur[j] = tickTgt[j];
          tickNodes[j].el.style.setProperty('--effect', tickCur[j].toFixed(4));
        }
        return;
      }
      if (raf) return;
      last = win.performance.now();
      raf = win.requestAnimationFrame(frame);
    }

    /* 指针监听挂在整根竖栏上，不挂在 ul 上 —— 刻度已经铺到 ul 之外，
       挂 ul 的话扫到上下两端的小刻度就没有反应。 */
    var railHost = nav.closest('.rail') || nav;
    railHost.addEventListener('pointermove', function (e) {
      var r = list.getBoundingClientRect();
      /* y 与 itemY/tickNodes.y 必须同处一个坐标系：量到的是视觉像素，
         存的格子是 CSS 像素（已除缩放）—— 这里同样除回去，
         否则指针在上、点亮的刻度在下（zoom 档实测）。 */
      var z = r.width / (list.clientWidth || 1) || 1;
      var y = (e.clientY - r.top) / z;
      items.forEach(function (li, i) {
        target[i] = smooth(Math.max(0, 1 - Math.abs(y - itemY[i]) / RADIUS));
      });
      for (var j = 0; j < tickNodes.length; j++) {
        tickTgt[j] = smooth(Math.max(0, 1 - Math.abs(y - tickNodes[j].y) / TICK_RADIUS));
      }
      start();
    }, { passive: true });

    railHost.addEventListener('pointerleave', function () {
      target = items.map(function () { return 0; });
      tickTgt = tickTgt.map(function () { return 0; });
      start();
    }, { passive: true });

    /* 当前区块：单页锚点，所以用滚动联动代替组件的 defaultActive。
       页面到底时最后一区可能永远进不了判定线，强制点亮它。 */
    var ids = items.map(function (li) { return li.getAttribute('data-sec'); });
    function spy() {
      var next = -1;
      ids.forEach(function (id, i) {
        var el = document.getElementById(id);
        if (el && el.getBoundingClientRect().top <= 160) next = i;
      });
      if (win.innerHeight + win.scrollY >= document.documentElement.scrollHeight - 40) {
        next = ids.length - 1;
      }
      if (next >= 0 && next !== active) { active = next; start(); }
    }
    var ticking = false;
    function onScroll() {
      if (ticking) return;
      ticking = true;
      win.requestAnimationFrame(function () { ticking = false; spy(); });
    }
    win.addEventListener('scroll', onScroll, { passive: true });
    win.addEventListener('resize', onScroll, { passive: true });

    items.forEach(function (li, i) {
      var link = li.querySelector('.rl-link');
      if (!link) return;
      // 点击立即置 active（组件也是这么做的），锚点跳转仍走默认行为
      link.addEventListener('click', function () {
        active = i;
        target = items.map(function () { return 0; });
        start();
      });
    });

    spy();
    start();
  }

  function mountNav() {
    mountRail();

    var groups = [].slice.call(document.querySelectorAll('.tb-nav.lsnav'))
      .map(function (nav) { return [].slice.call(nav.querySelectorAll('.ls-item')); })
      .filter(function (g) { return g.length > 0; });

    groups.forEach(function (items) {
      var last = Math.max(1, items.length - 1);
      var nav = items[0].parentElement;

      function focus(idx) {
        items.forEach(function (el, i) {
          var d = idx < 0 ? 1 : Math.min(1, Math.abs(i - idx) / last);
          el.style.setProperty('--d', d.toFixed(2));
          el.classList.toggle('near', idx >= 0 && Math.abs(i - idx) <= 1);
        });
      }
      items.forEach(function (el, i) {
        el.addEventListener('pointerenter', function () { focus(i); }, { passive: true });
        el.addEventListener('focus', function () { focus(i); });
      });
      nav.addEventListener('pointerleave', function () { focus(-1); }, { passive: true });
    });

    var all = [].slice.call(document.querySelectorAll('.ls-item'));
    var ids = all.map(function (el) { return el.getAttribute('data-sec'); });
    var raf = 0;
    function spy() {
      raf = 0;
      var current = -1;
      ids.forEach(function (id, i) {
        var el = document.getElementById(id);
        if (el && el.getBoundingClientRect().top <= 160) current = i;
      });
      if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 40) {
        current = ids.length - 1;
      }
      all.forEach(function (el, i) { el.classList.toggle('on', i === current); });
    }
    function wake() { if (!raf) raf = win.requestAnimationFrame(spy); }
    window.addEventListener('scroll', wake, { passive: true });
    window.addEventListener('resize', wake, { passive: true });
    spy();
  }

  function mountAll() {
    var n = 0;
    document.querySelectorAll('[data-fx]').forEach(function (el) {
      if (el.__tbFx) return;
      el.__tbFx = 1;
      var kind = el.getAttribute('data-fx');
      if (kind === 'magnet') { mountMagnet(el); n++; }
      else if (kind === 'countup') { mountCount(el); n++; }
      else if (kind === 'spark') { mountSpark(el); n++; }
      window.__TB_FX__.bound = n;
    });
    mountRise();
    mountNav();
    // 身份下拉（glideselect.js）也走同一个补挂点：它的宿主是 ui.html 拼出来的，
    // 刷新顶栏/切身份后节点会换新，所以每次 DOM 变动都扫一遍。
    if (window.TBGlide) window.TBGlide.mountAll();
    return n;
  }

  function boot() {
    window.__TB_FX__.bound = mountAll();
    window.__TB_FX__.cursor = mountCursor();
    // NiceGUI 往 DOM 里插新节点后（切换身份、上传结果），补挂一次
    var mo = new MutationObserver(function () { mountAll(); });
    mo.observe(document.body, { childList: true, subtree: true });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
