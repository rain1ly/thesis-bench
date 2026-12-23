/* SwipeRow —— vue-bits 同名组件的原生移植（零依赖）。
   用在通知面板的每一行：往左滑露出「删除／已读」，滑到底红块起跳，
   松手整行折叠删除。物理常数一项没改：
     HYST 10（横竖判向死区）  FLICK 110（甩动速度阈值 px/s）
     DECEL 0.998 / VMAX 1500（松手速度投影）  resistance 0.55（橡皮筋）
     commitAt 0.6（露出 60% 行宽即起跳）     collapseMs 200（折叠时长）
     EASE_OUT [.23,1,.32,1]                  SPRING duration .3 / bounce 0
   与 Vue 版的差异：
   1. props 走 data-*（目前只用默认值：direction=left、fullSwipe、closeOnAction）
   2. 弹簧是自己写的数值积分（半隐式欧拉，240Hz 子步）——
      motion-v 的 spring(duration, bounce) 就是 ζ=1-bounce、ω0=2π/duration 的
      阻尼弹簧，这里直接按物理式积分，省掉整个动画库
   3. 图标不用 @hugeicons，内联 SVG
   4. 提交/动作通过 CustomEvent('tb-swipe') 冒泡给 NiceGUI，detail={nid,kind}
   挂载：观察 .sw 节点（面板重建后新行自动接上），window.TBSwipe.mountAll()。
   行内容（.sw-row）由服务端渲染，本文件只负责「壳 + 手感」。 */
(function () {
  'use strict';

  var HYST = 10;
  var FLICK = 110;
  var DECEL = 0.998;
  var VMAX = 1500;
  var A = 72;            // 每个动作的宽度
  var RESIST = 0.55;     // 橡皮筋
  var COMMIT_AT = 0.6;   // 露出 60% 行宽即起跳
  var SNAP_BOUNCE = 0.2; // 甩动收尾的过冲
  var COLLAPSE_MS = 200; // 删除折叠时长

  function clamp(v, lo, hi) { return Math.min(hi, Math.max(lo, v)); }
  function rubber(o, dim, c) { return (o * dim * c) / (dim + c * Math.abs(o)); }
  function unrubber(y, dim, c) { return (y * dim) / (c * Math.max(1, dim - Math.abs(y))); }
  function project(v) { return ((v / 1000) * DECEL) / (1 - DECEL); }
  function velocityOf(hist) {
    if (hist.length < 2) return 0;
    var a = hist[0], b = hist[hist.length - 1];
    return ((b[1] - a[1]) / Math.max(1, b[0] - a[0])) * 1000;
  }
  var REDUCE = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* 阻尼弹簧：ζ = 1-bounce，ω0 = 2π/duration，半隐式欧拉积分。 */
  function spring(step, from, to, velocity, duration, bounce, done) {
    if (REDUCE) {
      step(to, 0);
      if (done) done();
      return function () {};
    }
    var zeta = clamp(1 - (bounce || 0), 0.05, 1);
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

  var ICON_DEL =
    '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" ' +
    'stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16"/><path d="M10 11v6"/><path d="M14 11v6"/>' +
    '<path d="M6 7l1 13h10l1-13"/><path d="M9 7V4h6v3"/></svg>';
  var ICON_READ =
    '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" ' +
    'stroke-linecap="round" stroke-linejoin="round"><path d="M20 6L9 17l-5-5"/></svg>';

  function mount(host) {
    if (host.__swBound) return;
    host.__swBound = 1;
    var row = host.querySelector('.sw-row');
    if (!row) return;

    var nid = host.getAttribute('data-nid');
    var unread = host.getAttribute('data-unread') === '1';
    // 单动作模式（备忘录行只有「删除」）：data-swipe-single="1" 时抽屉没有已读块
    var single = host.getAttribute('data-swipe-single') === '1';
    var primaryLabel = host.getAttribute('data-primary-label') || '删除';
    var s = -1;                       // direction: left
    var D = single ? A : 2 * A;
    var w = 0;
    var x = 0;                        // 行面位移（负值 = 向左开）
    var spread = 0;                   // 红块起跳展开 0→1
    var landed = 0;                   // 红块图标落位 0→1
    var phase = 'idle';               // idle | committing | collapsing
    var grip = null;
    var stopSpring = null;
    var stopSpread = null;
    var foldTimer = null;

    var inner = document.createElement('div');
    inner.className = 'sw-inner';
    var rail = document.createElement('div');
    rail.className = 'sw-rail';
    rail.setAttribute('aria-hidden', 'true');

    var readBtn = document.createElement('button');
    readBtn.type = 'button';
    readBtn.className = 'sw-act sw-sec' + (unread ? '' : ' is-dim');
    readBtn.innerHTML =
      '<span class="sw-act-in">' + ICON_READ + '<span>已读</span></span>';
    readBtn.style.right = A + 'px';
    readBtn.addEventListener('click', function (e) {
      e.stopPropagation();
      act('read');
    });

    var block = document.createElement('div');
    block.className = 'sw-block';
    var delBtn = document.createElement('button');
    delBtn.type = 'button';
    delBtn.className = 'sw-act sw-primary';
    delBtn.innerHTML =
      '<span class="sw-act-in">' + ICON_DEL + '<span>' + primaryLabel + '</span></span>';
    delBtn.addEventListener('click', function (e) {
      e.stopPropagation();
      act('del');
    });
    block.appendChild(delBtn);

    if (!single) rail.appendChild(readBtn);
    rail.appendChild(block);

    var parent = row.parentNode;
    parent.insertBefore(inner, row);
    inner.appendChild(rail);
    inner.appendChild(row);
    row.classList.add('sw-surface');

    // 行高跟随内容：MutationObserver 在空壳刚插入时就会触发挂载，
    // 那一刻 offsetHeight 还是 0（服务端的行内容晚一拍才到），
    // 所以不能用「挂载时量一次」——用 ResizeObserver 盯着行面，内容到了自动补高。
    var lastH = -1;
    var syncH = function () {
      if (phase === 'collapsing') return;      // 折叠中不许回弹
      var h = row.offsetHeight;
      if (h > 0 && h !== lastH) {
        lastH = h;
        host.style.height = h + 'px';
      }
    };
    var ro = new ResizeObserver(syncH);
    ro.observe(row);
    syncH();

    function exposed() { return -x; }
    function commitPoint() { return Math.max(COMMIT_AT * w, D + A / 2); }
    function canCommit() { return commitPoint() <= w; }

    function paint() {
      var e = exposed();
      var shift = spread * Math.max(0, e - A);
      row.style.transform = 'translateX(' + x + 'px)';
      rail.style.transform = 'translateX(' + Math.max(0, D - e) + 'px)';
      block.style.transform = 'translateX(' + (-shift) + 'px)';
      delBtn.querySelector('.sw-act-in').style.transform =
        'translateX(' + (landed * (shift - (w - A) / 2)) + 'px)';
    }

    function map(raw) {
      var d = D, c = RESIST;
      if (raw < 0) return rubber(raw, w, c);
      if (raw <= d) return raw;
      if (!canCommit()) return d + rubber(raw - d, w, c);
      var C = commitPoint();
      var knee = d + (C - d) / c;
      return raw <= knee ? d + c * (raw - d) : C + rubber(raw - knee, w, c);
    }
    function inv(ex) {
      var d = D, c = RESIST;
      if (ex < 0) return unrubber(ex, w, c);
      if (ex <= d) return ex;
      if (!canCommit()) return d + unrubber(ex - d, w, c);
      var C = commitPoint();
      var knee = d + (C - d) / c;
      return ex <= C ? d + (ex - d) / c : knee + unrubber(ex - C, w, c);
    }

    function stopAll() {
      if (stopSpring) { stopSpring(); stopSpring = null; }
    }
    function springX(target, v, duration, bounce, done) {
      stopAll();
      stopSpring = spring(
        function (nx) { x = nx; paint(); },
        x, target, v, duration, bounce, done
      );
    }
    function springSpread(on) {
      var from = spread;
      if ((from === 1) === on) return;
      if (stopSpread) { stopSpread(); stopSpread = null; }
      stopSpread = spring(function (nv) { spread = nv; paint(); },
        from, on ? 1 : 0, 0, 0.3, 0);
    }

    function dispatch(kind) {
      host.dispatchEvent(new CustomEvent('tb-swipe', {
        bubbles: true,
        detail: { nid: Number(nid), kind: kind }
      }));
    }

    function commit(kind, v) {
      if (phase !== 'idle') return;
      phase = 'committing';
      springSpread(true);
      // 红块铺满 + 行面滑出屏幕，随后折叠（目标/速度都乘 s：direction=left 时 x 为负）
      spring(function (nv) { landed = nv; paint(); }, landed, 1, 0, 0.3, 0);
      springX(s * w, s * v, 0.3, 0, fold);
      function fold() {
        phase = 'collapsing';
        host.classList.add('is-collapsing');
        if (lastH > 0) host.style.height = lastH + 'px';   // 先钉住当前高度
        void host.offsetHeight;                            // 强制回流，让过渡从定值起步
        host.style.height = '0px';
        host.style.opacity = '0';
        foldTimer = setTimeout(function () {
          dispatch(kind);
          host.remove();
        }, COLLAPSE_MS);
      }
    }

    function act(kind) {
      if (phase !== 'idle') return;
      if (kind === 'del') { commit('del', 0); return; }
      // 已读：收抽屉，事务发给服务端
      dispatch('read');
      springX(0, 0, 0.3, 0);
    }

    function move(e) {
      var g = grip;
      if (!g || g.id !== e.pointerId) return;
      if (g.grab === null) {
        var dx = e.clientX - g.x0;
        var dy = e.clientY - g.y0;
        if (Math.abs(dx) < HYST || Math.abs(dx) < Math.abs(dy)) return;
        g.grab = s * (g.x0 + Math.sign(dx) * HYST) - inv(exposed());
        g.moved = true;
        host.setAttribute('data-dragging', '');
        // 拖拽确认了才捕获：pointerdown 就捕获的话，pointerup 会被重定向到
        // 行 DIV，click 的目标跟着变成行 —— 行内容里的按钮（勾选框等）
        // 收不到点击。拖拽跟踪靠 window 级监听，捕获只是锦上添花。
        try { row.setPointerCapture(e.pointerId); } catch (err) {}
      }
      var ex = map(s * e.clientX - g.grab);
      x = s * ex;
      paint();
      g.hist.push([performance.now(), ex]);
      if (g.hist.length > 4) g.hist.shift();
      springSpread(canCommit() && ex >= commitPoint());
    }

    function up(e) {
      var g = grip;
      if (!g || g.id !== e.pointerId) return;
      grip = null;
      unwatch();
      host.removeAttribute('data-dragging');
      try { row.releasePointerCapture(e.pointerId); } catch (err) {}
      if (g.moved) {
        // 拖过的松手不算点击：吞掉紧接着那一次 click，避免误开通知
        var swallow = function (ce) { ce.stopPropagation(); ce.preventDefault(); };
        host.addEventListener('click', swallow, { capture: true, once: true });
        setTimeout(function () { host.removeEventListener('click', swallow, true); }, 80);
      }
      var ex = exposed();
      var v = velocityOf(g.hist);
      if (!g.moved) {
        // 原地点：开着就收抽屉；收着就让行内容自己的 click 走
        if (exposed() > 2) springX(0, 0, 0.3, 0);
        return;
      }
      if (canCommit() && ex >= commitPoint()) { commit('del', v); return; }
      var target = Math.abs(v) >= FLICK ? (v > 0 ? D : 0)
        : (ex + project(v) > D / 2 ? D : 0);
      springSpread(false);
      springX(s * target, s * v, Math.abs(v) >= FLICK ? 0.4 : 0.3,
        Math.abs(v) >= FLICK ? SNAP_BOUNCE : 0);
    }

    var unwatch = function () {};
    row.addEventListener('pointerdown', function (e) {
      if (phase !== 'idle' || grip || e.button !== 0) return;
      stopAll();
      grip = {
        id: e.pointerId, x0: e.clientX, y0: e.clientY,
        grab: null, moved: false, hist: [], touch: e.pointerType === 'touch'
      };
      var onMove = function (ev) { if (ev.isTrusted) move(ev); };
      var onUp = function (ev) { if (ev.isTrusted) up(ev); };
      window.addEventListener('pointermove', onMove);
      window.addEventListener('pointerup', onUp);
      window.addEventListener('pointercancel', onUp);
      unwatch = function () {
        window.removeEventListener('pointermove', onMove);
        window.removeEventListener('pointerup', onUp);
        window.removeEventListener('pointercancel', onUp);
      };
    });

    // 宽度取 inner 实宽（面板内边距之后）
    w = inner.offsetWidth || 328;
    paint();
  }

  function mountAll(root) {
    (root || document).querySelectorAll('.sw:not([data-swipe-ready])').forEach(function (h) {
      h.setAttribute('data-swipe-ready', '');
      mount(h);
    });
  }

  // 面板每次重建都会冒出新行 —— MutationObserver 兜底补挂
  var obs = new MutationObserver(function () { mountAll(); });
  function start() {
    mountAll();
    obs.observe(document.body, { childList: true, subtree: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();

  window.TBSwipe = { mountAll: mountAll, mount: mount };
})();
