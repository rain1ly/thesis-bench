/* TechText —— vue-bits.dev 那个组件的原生 JS 移植。
 *
 * 原组件是 Vue + TS，真正干活的全在 onMounted 里的一段 canvas 代码，没有任何依赖，
 * 所以能一段段搬过来。改的只有三处，其余连常数都没动：
 *   1. props 从 data-* 读（text / hollow / reveal / specks / drag / sweep / kick / guides）
 *   2. 去掉 intro（type / assemble / metrics）：那是进场动画，字标要「一上屏就是成品」
 *   3. 加 hollow：把某一行的描边固定成 1 —— 字标里 BENCH 那行本来就是空心
 *
 * 挂载：<span class="tt-line" data-techtext="THESIS" data-sweep="1"></span>
 *       JS 自己在里面建 canvas，尺寸取容器；字号从 CSS 变量 --tt-size 读，
 *       容器高 = --tt-size × 1.52 时拟合比正好是 1（组件按 height×0.66 拟合）。
 *
 * 效果就是组件那五件：
 *   · 指针下的那一格字母实心→虚线轮廓（reveal=letter）
 *   · 指针离开后自己从左到右扫（sweep）
 *   · 选择框带着四角刻度和尺寸标签滑过去，框边有方点闪
 *   · 按住字母能拖走，松手弹回（bounce）
 *   · 点一下字母往上跳，邻居跟着荡一下，各自留下虚线残影
 */
(function () {
  if (window.__TB_TECHTEXT__) return;
  window.__TB_TECHTEXT__ = 1;

  var reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  /* 字标是两行两个实例。指针压在其中一行时，另一行的空闲扫光必须停 ——
     否则屏上会同时有两个选择框（一个跟着指针、一个自己扫），看着像重影。 */
  var hot = 0;
  var SPRING = 320;
  var FALLOFF_STEPS = 8;
  var KICK_DECAY = 0.62;
  var LABEL_FONT = '10px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';
  var INHERIT = /^(currentcolor|inherit)$/i;

  function clamp01(v) { return Math.min(1, Math.max(0, Number(v) || 0)); }
  function smoothstep(e0, e1, v) {
    var t = clamp01((v - e0) / (e1 - e0));
    return t * t * (3 - 2 * t);
  }
  function approach(cur, tgt, dt, sec) { return cur + (tgt - cur) * (1 - Math.exp(-dt / sec)); }
  function signed(v) { return v > 0 ? '+' + v : v < 0 ? '−' + (-v) : '0'; }

  /* 逐字种子：给每个字母一个稳定的随机序列（方点的节奏、拖拽方向都靠它） */
  function noise() {
    var h = 2166136261;
    for (var i = 0; i < arguments.length; i++) {
      var v = arguments[i];
      h = Math.imul(h ^ (v | 0), 16777619);
      h ^= h >>> 13;
      h = Math.imul(h, 0x5bd1e995);
      h ^= h >>> 15;
    }
    return (h >>> 0) / 4294967296;
  }

  function mount(host) {
    if (host.__ttBound) return;
    host.__ttBound = 1;

    /* CSS 侧 .tt-canvas 的左右溢出量（--tt-bleed），两边必须一致，
       否则字标会比下面的「论文工坊」偏一点 */
    var BLEED = parseFloat(getComputedStyle(host).getPropertyValue('--tt-bleed')) || 8;

    var canvas = document.createElement('canvas');
    canvas.className = 'tt-canvas';
    host.appendChild(canvas);
    var ctx = canvas.getContext('2d');
    if (!ctx) return;
    var scratch = document.createElement('canvas');
    var sctx = scratch.getContext('2d');

    var S = {
      text: host.getAttribute('data-techtext') || '',
      hollow: host.getAttribute('data-hollow') === '1',
      reveal: host.getAttribute('data-reveal') || 'letter',
      reach: parseFloat(host.getAttribute('data-reach')) || 200,
      softness: 0.7,
      dashLength: 4,
      dashGap: 2,
      strokeWidth: parseFloat(host.getAttribute('data-stroke')) || 1.5,
      lineStyle: host.getAttribute('data-line') === 'solid' ? 'solid' : 'dashed',
      specks: host.getAttribute('data-specks') === null ? 15 : parseInt(host.getAttribute('data-specks'), 10) || 0,
      selection: host.getAttribute('data-selection') !== '0',
      labels: host.getAttribute('data-labels') !== '0',
      draggable: host.getAttribute('data-drag') !== '0',
      bounce: 0.4,
      sweep: host.getAttribute('data-sweep') !== '0',
      speed: 1,
      clickKick: host.getAttribute('data-kick') !== '0',
      guides: host.getAttribute('data-guides') === '1',
      spacing: parseFloat(host.getAttribute('data-spacing') || '-0.035'),
      weight: parseFloat(host.getAttribute('data-weight') || '900')
    };

    var moves = 0, leaves = 0;
    var width = 1, height = 1, dpr = 1;
    var raf = 0, last = 0, visible = false, alive = true, sizeDirty = true;
    var layoutKey = '', word = null, glyphs = [];
    var presence = 0, clock = 0, pulse = 0, placed = false;
    var dragging = -1, guideAlpha = 0;
    var kicks = [];
    var press = { x: 0, y: 0, time: 0, index: -1 };
    var pointer = { x: 0, y: 0, inside: false };
    var grab = { x: 0, y: 0 };
    var lens = { x: 0, y: 0 };
    var frame = { x1: 0, y1: 0, x2: 0, y2: 0, alpha: 0, index: -1 };

    function size() {
      var v = parseFloat(getComputedStyle(host).getPropertyValue('--tt-size'));
      return v > 0 ? v : 64;
    }
    /* 有效缩放 = 视觉宽 / 布局宽（宽屏等比方案给 .wrap 加了 zoom，
       canvas 的背衬与指针坐标都要按它换算 —— getComputedStyle().zoom
       只反映元素自身的 zoom 属性，祖先的不算数，必须用比值反推）。 */
    function effScale() {
      if (canvas.clientWidth < 1) return 1;
      return canvas.getBoundingClientRect().width / canvas.clientWidth;
    }
    function family() {
      return getComputedStyle(host).fontFamily || 'sans-serif';
    }
    function fontFor(sz) { return S.weight + ' ' + sz + 'px ' + family(); }
    function setFont(t, sz) {
      t.font = fontFor(sz);
      try { t.letterSpacing = (S.spacing * sz) + 'px'; } catch (e) { /* 老浏览器没有这个属性 */ }
      t.textAlign = 'left';
      t.textBaseline = 'alphabetic';
    }
    function palette() {
      var cc = getComputedStyle(host).color || '#111111';
      var accent = host.getAttribute('data-accent');
      if (!accent || INHERIT.test(accent)) accent = cc;
      return { ink: cc, accent: accent };
    }

    /* 逐字精灵：实心一张、虚线轮廓一张。两者都按 dpr 预渲染，
       每帧只做 drawImage —— 组件原来就是这么干的，几十个字母也不掉帧。 */
    function sprite(view, glyph, stroke, ink) {
      var pad = Math.ceil(S.strokeWidth * 2 + 4);
      var left = glyph.box.x1 - pad;
      var top = glyph.box.y1 - pad;
      var w = glyph.box.x2 - glyph.box.x1 + pad * 2;
      var h = glyph.box.y2 - glyph.box.y1 + pad * 2;
      var image = document.createElement('canvas');
      image.width = Math.max(1, Math.ceil(w * dpr));
      image.height = Math.max(1, Math.ceil(h * dpr));
      var c = image.getContext('2d');
      if (!c) return { image: image, left: left, top: top };
      c.setTransform(dpr, 0, 0, dpr, -left * dpr, -top * dpr);
      setFont(c, view.size);
      if (stroke) {
        c.lineJoin = 'round';
        c.lineWidth = S.strokeWidth * 2;
        c.lineCap = 'butt';
        c.strokeStyle = ink;
        if (S.lineStyle !== 'solid') c.setLineDash([Math.max(1, S.dashLength), Math.max(1, S.dashGap)]);
        c.strokeText(glyph.char, glyph.x, view.baseline);
        c.setLineDash([]);
        /* 只留外轮廓：先描边，再把字腔擦掉（destination-out 一次到底） */
        c.globalCompositeOperation = 'destination-out';
        c.fillStyle = '#000000';
        c.fillText(glyph.char, glyph.x, view.baseline);
        c.globalCompositeOperation = 'source-over';
      } else {
        c.fillStyle = ink;
        c.fillText(glyph.char, glyph.x, view.baseline);
      }
      return { image: image, left: left, top: top };
    }

    function layout(ink) {
      var fs = size();
      var key = [S.text, family(), S.weight, fs, S.spacing, ink, S.dashLength, S.dashGap,
                 S.strokeWidth, width, height, dpr].join('|');
      if (key === layoutKey && word) return word;
      layoutKey = key;

      var probe = sctx;
      setFont(probe, fs);
      var m = probe.measureText(S.text);
      /* 拟合：宽度只许用 90%，高度只许用 66%（给换行/下伸留余地）。
         容器高按 --tt-size × 1.52 给，这一比就正好是 1。 */
      var fit = Math.min(1, (width * 0.9) / Math.max(m.actualBoundingBoxLeft + m.actualBoundingBoxRight, 1),
                         (height * 0.66) / Math.max(m.actualBoundingBoxAscent + m.actualBoundingBoxDescent, 1));
      var sz = fs * fit;
      setFont(probe, sz);
      m = probe.measureText(S.text);
      var inkWidth = m.actualBoundingBoxLeft + m.actualBoundingBoxRight;
      var inkHeight = m.actualBoundingBoxAscent + m.actualBoundingBoxDescent;
      /* 左边留 BLEED：第一个字母的选择框（-6px）和它上方那行尺寸标签
         都会伸到字墨外面，不留就贴着 canvas 左缘被切掉。
         canvas 在 CSS 里也向左右各溢出同样的量，所以字墨仍与卡片左边齐。 */
      var start = BLEED;
      var x = start + m.actualBoundingBoxLeft;
      var baseline = (height - inkHeight) / 2 + m.actualBoundingBoxAscent;
      var xHeight = baseline - probe.measureText('x').actualBoundingBoxAscent;
      var capHeight = baseline - probe.measureText('H').actualBoundingBoxAscent;
      var ascender = baseline - probe.measureText('d').actualBoundingBoxAscent;
      var descender = baseline + probe.measureText('p').actualBoundingBoxDescent;
      var top = baseline - m.actualBoundingBoxAscent;
      var bottom = baseline + m.actualBoundingBoxDescent;
      var inkTop = Math.min(top, capHeight) - 2;
      var inkBottom = Math.max(bottom, baseline) + 2;

      word = {
        size: sz, baseline: baseline,
        left: x - m.actualBoundingBoxLeft,
        right: x + m.actualBoundingBoxRight,
        top: top, bottom: bottom,
        lines: [
          { y: baseline, label: 'baseline' },
          { y: xHeight, label: 'x-height' },
          { y: capHeight, label: 'cap height' },
          { y: descender, label: 'descender' }
        ],
        bands: []
      };

      var chars = Array.from(S.text);
      var previous = glyphs;
      glyphs = [];
      var prefix = '';
      chars.forEach(function (ch, i) {
        prefix += ch;
        var own = probe.measureText(ch);
        var gx = x + probe.measureText(prefix).width - own.width;
        if (!ch.trim()) return;
        var base = {
          char: ch, x: gx,
          box: {
            x1: gx - own.actualBoundingBoxLeft,
            y1: baseline - own.actualBoundingBoxAscent,
            x2: gx + own.actualBoundingBoxRight,
            y2: baseline + own.actualBoundingBoxDescent
          }
        };
        var kept = previous[glyphs.length];
        var same = kept && kept.char === ch && kept.index === i;
        glyphs.push({
          char: base.char, x: base.x, box: base.box, index: i,
          offset: same ? kept.offset : { x: 0, y: 0 },
          velocity: same ? kept.velocity : { x: 0, y: 0 },
          outline: same ? kept.outline : (S.hollow ? 1 : 0),
          fill: sprite(word, base, false, ink),
          dashes: sprite(word, base, true, ink)
        });
      });
      if (dragging >= 0 && glyphs[dragging] === undefined) dragging = -1;
      if (frame.index >= 0 && glyphs[frame.index] === undefined) frame.index = -1;
      return word;
    }

    function glyphAt(x, y) {
      if (!word || y < word.top - 24 || y > word.bottom + 24) return -1;
      var best = -1, bestD = Infinity;
      glyphs.forEach(function (g, i) {
        var x1 = g.box.x1 + g.offset.x, x2 = g.box.x2 + g.offset.x;
        var d = x < x1 ? x1 - x : x > x2 ? x - x2 : 0;
        if (d < bestD) { bestD = d; best = i; }
      });
      return bestD < 28 ? best : -1;
    }

    function falloff(target, cx, cy, radius, strength, softness) {
      var inner = Math.min(1, Math.max(0, 1 - softness));
      var g = target.createRadialGradient(cx, cy, 0, cx, cy, radius);
      g.addColorStop(0, 'rgba(0,0,0,' + strength + ')');
      if (inner > 0.995) {
        g.addColorStop(0.995, 'rgba(0,0,0,' + strength + ')');
        g.addColorStop(1, 'rgba(0,0,0,0)');
        return g;
      }
      for (var i = 0; i <= FALLOFF_STEPS; i++) {
        var t = i / FALLOFF_STEPS;
        var eased = t * t * (3 - 2 * t);
        g.addColorStop(inner + (1 - inner) * t, 'rgba(0,0,0,' + strength * (1 - eased) + ')');
      }
      return g;
    }

    function blit(target, art, dx, dy, ox, oy) {
      target.drawImage(art.image,
        Math.round((art.left + dx) * dpr - ox),
        Math.round((art.top + dy) * dpr - oy));
    }

    /* reveal = area：指针一圈内的字母渐变成轮廓（不是整格切换）。
       字标用的是 letter，这段留作可选：data-reveal="area"。 */
    function drawReveal() {
      var radius = S.reach * dpr, cx = lens.x * dpr, cy = lens.y * dpr;
      ctx.globalCompositeOperation = 'destination-out';
      ctx.fillStyle = falloff(ctx, cx, cy, radius, presence, S.softness);
      ctx.fillRect(cx - radius, cy - radius, radius * 2, radius * 2);
      ctx.globalCompositeOperation = 'source-over';
      var x0 = Math.max(0, Math.floor(cx - radius));
      var y0 = Math.max(0, Math.floor(cy - radius));
      var x1 = Math.min(canvas.width, Math.ceil(cx + radius));
      var y1 = Math.min(canvas.height, Math.ceil(cy + radius));
      if (x1 <= x0 || y1 <= y0) return;
      var w = x1 - x0, h = y1 - y0;
      if (scratch.width < w || scratch.height < h) {
        scratch.width = Math.max(scratch.width, w);
        scratch.height = Math.max(scratch.height, h);
      }
      sctx.setTransform(1, 0, 0, 1, 0, 0);
      sctx.globalCompositeOperation = 'source-over';
      sctx.clearRect(0, 0, w, h);
      glyphs.forEach(function (g) { blit(sctx, g.dashes, g.offset.x, g.offset.y, x0, y0); });
      sctx.globalCompositeOperation = 'destination-in';
      sctx.fillStyle = falloff(sctx, cx - x0, cy - y0, radius, 1, S.softness);
      sctx.fillRect(0, 0, w, h);
      sctx.globalCompositeOperation = 'source-over';
      ctx.globalAlpha = presence;
      ctx.drawImage(scratch, 0, 0, w, h, x0, y0, w, h);
      ctx.globalAlpha = 1;
    }

    function crisp(v) { return (Math.round(v * dpr) + 0.5) / dpr; }

    function perimeterPoint(dist, w, h) {
      var per = 2 * (w + h);
      var d = ((dist % per) + per) % per;
      if (d < w) return [frame.x1 + d, frame.y1, 0, -1];
      d -= w;
      if (d < h) return [frame.x2, frame.y1 + d, 1, 0];
      d -= h;
      if (d < w) return [frame.x2 - d, frame.y2, 0, 1];
      d -= w;
      return [frame.x1, frame.y2 - d, -1, 0];
    }

    /* 框边那些方点：每颗有自己的寿命和明暗，还各有大小档位 —— 这是组件的辨识度 */
    function drawSpecks(a, accent) {
      var w = frame.x2 - frame.x1, h = frame.y2 - frame.y1;
      if (w < 2 || h < 2) return;
      var per = 2 * (w + h), seed = frame.index + 1, grid = 3;
      ctx.fillStyle = accent;
      ctx.strokeStyle = accent;
      for (var k = 0; k < S.specks; k++) {
        var period = 0.5 + noise(seed, k, 11) * 1.2;
        var t = pulse / period + noise(seed, k, 17);
        var cycle = Math.floor(t), life = t - cycle;
        if (life > 0.7) continue;
        var pt = perimeterPoint(noise(seed, k, cycle) * per, w, h);
        var pick = noise(seed, k, cycle, 2);
        var sz = pick < 0.46 ? 2 : pick < 0.7 ? 3 : pick < 0.84 ? 5 : pick < 0.94 ? 8 : 11;
        var large = sz >= 8;
        var out = (large ? 9 : 4) + Math.floor(noise(seed, k, cycle, 1) * 5) * grid;
        var x = frame.x1 + Math.round((pt[0] + pt[2] * out - frame.x1) / grid) * grid;
        var y = frame.y1 + Math.round((pt[1] + pt[3] * out - frame.y1) / grid) * grid;
        var tone = noise(seed, k, cycle, 3);
        var blink = life < 0.06 || (life > 0.32 && life < 0.36) ? 0.35 : 1;
        ctx.globalAlpha = a * (large ? 0.3 + 0.4 * tone : 0.3 + 0.6 * tone) * blink;
        var left = Math.round(x - sz / 2), top = Math.round(y - sz / 2);
        if (tone < 0.26 || (large && tone < 0.78)) {
          ctx.strokeRect(left + 0.5, top + 0.5, sz, sz);
          if (large && tone > 0.5) ctx.fillRect(Math.round(x) - 1, Math.round(y) - 1, 2, 2);
        } else {
          ctx.fillRect(left, top, sz, sz);
        }
      }
      for (var j = 0; j < 2; j++) {
        var head = (pulse * 0.42 * S.speed + j * 0.5) * per;
        for (var i = 0; i < 4; i++) {
          var q = perimeterPoint(head - i * 6, w, h);
          var s2 = i === 0 ? 3 : 2;
          ctx.globalAlpha = a * [0.95, 0.55, 0.32, 0.16][i];
          ctx.fillRect(Math.round(q[0] - s2 / 2), Math.round(q[1] - s2 / 2), s2, s2);
        }
      }
      ctx.globalAlpha = 1;
    }

    function drawFrame(accent) {
      var g = glyphs[frame.index];
      if (!g || frame.alpha < 0.01) return;
      var a = frame.alpha;
      var x1 = crisp(frame.x1), y1 = crisp(frame.y1), y2 = crisp(frame.y2), x2 = crisp(frame.x2);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.fillStyle = accent;
      ctx.strokeStyle = accent;
      ctx.lineWidth = 1;

      /* 被拖走的字母：从原位拉一根虚线到它现在的中心 */
      var moved = Math.hypot(g.offset.x, g.offset.y);
      if (moved > 1) {
        var hx = (g.box.x1 + g.box.x2) / 2, hy = (g.box.y1 + g.box.y2) / 2;
        ctx.beginPath();
        ctx.moveTo(hx, hy);
        ctx.lineTo(hx + g.offset.x, hy + g.offset.y);
        ctx.setLineDash([3, 4]);
        ctx.globalAlpha = 0.45 * a;
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.beginPath();
        ctx.rect(Math.round(hx) - 2, Math.round(hy) - 2, 4, 4);
        ctx.globalAlpha = 0.7 * a;
        ctx.fill();
      }

      ctx.beginPath();
      ctx.rect(x1, y1, x2 - x1, y2 - y1);
      ctx.globalAlpha = 0.5 * a;
      ctx.stroke();

      ctx.beginPath();
      [[x1, y1], [x2, y1], [x2, y2], [x1, y2]].forEach(function (p) {
        ctx.rect(Math.round(p[0]) - 2, Math.round(p[1]) - 2, 5, 5);
      });
      ctx.globalAlpha = 0.95 * a;
      ctx.fill();
      ctx.globalAlpha = 1;

      if (S.specks > 0) drawSpecks(a, accent);
      if (!S.labels) return;

      ctx.font = LABEL_FONT;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'bottom';
      ctx.fillStyle = accent;
      ctx.globalAlpha = 0.62 * a;
      var label = moved > 1
        ? signed(Math.round(g.offset.x)) + ', ' + signed(Math.round(-g.offset.y))
        : g.char + '  ' + Math.round(g.box.x2 - g.box.x1) + ' × ' + Math.round(g.box.y2 - g.box.y1);
      ctx.fillText(label, Math.round(frame.x1), Math.round(frame.y1) - 7);
      ctx.globalAlpha = 1;
    }

    /* 字体度量线（基线 / x 高 / 大写高 / 下伸）。字标没开，留着给 data-guides="1" */
    function drawLines(accent, alpha) {
      var pad = Math.max(12, word.size * 0.12);
      var x1 = Math.round(word.left - pad), x2 = Math.round(word.right + pad);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.strokeStyle = accent;
      ctx.fillStyle = accent;
      ctx.lineWidth = 1;
      ctx.font = LABEL_FONT;
      ctx.textBaseline = 'middle';
      word.lines.forEach(function (line) {
        var y = crisp(line.y);
        ctx.globalAlpha = alpha * 0.4;
        ctx.beginPath();
        ctx.moveTo(x1, y);
        ctx.lineTo(x2, y);
        ctx.stroke();
        ctx.globalAlpha = alpha * 0.9;
        ctx.fillRect(x1 - 1, Math.round(line.y) - 1, 3, 3);
        ctx.fillRect(x2 - 1, Math.round(line.y) - 1, 3, 3);
        if (S.labels) {
          ctx.globalAlpha = alpha * 0.62;
          ctx.fillText(line.label, x2 + 8, Math.round(line.y));
        }
      });
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.globalAlpha = 1;
    }

    function kick(index) {
      var strength = (word ? word.size : 120) * 11;
      kicks.push({ index: index, at: pulse, velocity: strength });
      for (var d = 1; d < glyphs.length; d++) {
        var v = strength * Math.pow(KICK_DECAY, d);
        if (v < 30) break;
        [index - d, index + d].forEach(function (j) {
          if (j >= 0 && j < glyphs.length) kicks.push({ index: j, at: pulse + d * 0.055, velocity: v });
        });
      }
      wake();
    }

    function tick(now) {
      raf = 0;
      if (!host.isConnected) { alive = false; return; }
      if (sizeDirty) {
        sizeDirty = false;
        /* 量 canvas 而不是 host：canvas 是绝对定位、向上下各溢出 0.57 字号，
           host 只是「字墨那一行」的命中区（见 theme.css）。量错就会把字缩掉。
           dpr 里并入有效缩放：zoom 容器会把 canvas 视觉放大，背衬不加密就会糊。 */
        width = Math.max(1, canvas.clientWidth);
        height = Math.max(1, canvas.clientHeight);
        dpr = Math.min((window.devicePixelRatio || 1) * effScale(), 3.5);
        var pw = Math.round(width * dpr), ph = Math.round(height * dpr);
        if (canvas.width !== pw) canvas.width = pw;
        if (canvas.height !== ph) canvas.height = ph;
      }
      var dt = Math.min(0.05, Math.max(0.001, (now - last) / 1000));
      last = now;
      var pal = palette();
      var view = layout(pal.ink);
      var damping = 2 * Math.sqrt(SPRING) * (1 - clamp01(S.bounce) * 0.96);

      var sweeping = S.sweep && !reduce && !pointer.inside && !hot && dragging < 0
        && !document.documentElement.classList.contains('tb-lowfx');   // 低动效：扫光停
      if (sweeping) clock += dt * S.speed;
      pulse += dt;

      /* 指针不动时的扫光：一个虚拟镜头从左到右来回过一遍 */
      var tx = pointer.x, ty = pointer.y;
      if (sweeping) {
        tx = view.left + (view.right - view.left) * (0.5 - 0.5 * Math.cos(clock * 0.45));
        ty = view.top + (view.bottom - view.top) * (0.45 + 0.1 * Math.sin(clock * 0.8));
      }
      var active = pointer.inside || sweeping || dragging >= 0;
      if (active && !placed) { lens.x = tx; lens.y = ty; }
      if (active) {
        var lag = pointer.inside ? 0.05 : 0.22;
        lens.x = approach(lens.x, tx, dt, lag);
        lens.y = approach(lens.y, ty, dt, lag);
      }
      placed = active;
      presence = approach(presence, S.reveal === 'area' && active && dragging < 0 ? 1 : 0, dt, 0.16);

      for (var k = kicks.length - 1; k >= 0; k--) {
        if (kicks[k].at > pulse) continue;
        var gk = glyphs[kicks[k].index];
        if (gk) gk.velocity.y -= kicks[k].velocity;
        kicks.splice(k, 1);
      }

      var moving = false;
      glyphs.forEach(function (g, i) {
        if (i === dragging) {
          g.offset.x = approach(g.offset.x, pointer.x - grab.x, dt, 0.03);
          g.offset.y = approach(g.offset.y, pointer.y - grab.y, dt, 0.03);
          g.velocity.x = 0;
          g.velocity.y = 0;
          moving = true;
          return;
        }
        if (Math.abs(g.offset.x) < 0.05 && Math.abs(g.offset.y) < 0.05 &&
            Math.hypot(g.velocity.x, g.velocity.y) < 0.5) {
          g.offset.x = 0; g.offset.y = 0; g.velocity.x = 0; g.velocity.y = 0;
          return;
        }
        g.velocity.x += (-SPRING * g.offset.x - damping * g.velocity.x) * dt;
        g.velocity.y += (-SPRING * g.offset.y - damping * g.velocity.y) * dt;
        g.offset.x += g.velocity.x * dt;
        g.offset.y += g.velocity.y * dt;
        moving = true;
      });

      var focus = dragging >= 0 ? dragging : active ? glyphAt(lens.x, lens.y) : -1;

      if (focus >= 0 && S.selection) {
        var fg = glyphs[focus];
        var bx1 = fg.box.x1 + fg.offset.x - 6;
        var by1 = fg.box.y1 + fg.offset.y - 6;
        var bx2 = fg.box.x2 + fg.offset.x + 6;
        var by2 = fg.box.y2 + fg.offset.y + 6;
        if (frame.index < 0 || frame.alpha < 0.02) {
          frame.x1 = bx1; frame.y1 = by1; frame.x2 = bx2; frame.y2 = by2;
        }
        var glide = focus === dragging ? 0.02 : 0.08;
        frame.x1 = approach(frame.x1, bx1, dt, glide);
        frame.y1 = approach(frame.y1, by1, dt, glide);
        frame.x2 = approach(frame.x2, bx2, dt, glide);
        frame.y2 = approach(frame.y2, by2, dt, glide);
        frame.index = focus;
      }
      frame.alpha = approach(frame.alpha, focus >= 0 && S.selection ? 1 : 0, dt, 0.1);

      glyphs.forEach(function (g, i) {
        /* hollow：整行固定在描边态，不跟指针走（BENCH 那行本来就要空心） */
        var target = S.hollow ? 1 : S.reveal === 'letter' && i === focus && i !== dragging ? 1 : 0;
        g.outline = approach(g.outline, target, dt, 0.09);
        if (Math.abs(g.outline - target) > 0.002) moving = true;
        else g.outline = target;
      });

      guideAlpha = approach(guideAlpha, S.guides && (focus >= 0 || presence > 0.4) ? 1 : 0, dt, 0.14);

      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.globalCompositeOperation = 'source-over';
      ctx.globalAlpha = 1;
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      glyphs.forEach(function (g) {
        if (Math.hypot(g.offset.x, g.offset.y) > 1) {
          ctx.globalAlpha = Math.min(1, Math.hypot(g.offset.x, g.offset.y) / 24) * 0.55;
          blit(ctx, g.dashes, 0, 0, 0, 0);
          ctx.globalAlpha = 1;
        }
      });
      if (guideAlpha > 0.005) drawLines(pal.accent, guideAlpha * 0.6);
      glyphs.forEach(function (g) {
        if (g.outline < 0.999) {
          ctx.globalAlpha = 1 - g.outline;
          blit(ctx, g.fill, g.offset.x, g.offset.y, 0, 0);
        }
        if (g.outline > 0.001) {
          ctx.globalAlpha = g.outline;
          blit(ctx, g.dashes, g.offset.x, g.offset.y, 0, 0);
        }
        ctx.globalAlpha = 1;
      });
      if (presence > 0.001) drawReveal();
      drawFrame(pal.accent);
      /* 给自动化验收留的读数口：当前聚焦哪一格、指针在不在里面。
         只写一个对象，不参与布局，也不触发重绘。 */
      host.__ttState = { focus: focus, inside: pointer.inside, lensX: Math.round(lens.x),
                         frameAlpha: +frame.alpha.toFixed(2), moves: moves, leaves: leaves };

      var settling = moving || kicks.length > 0 ||
        (guideAlpha > 0.005 && guideAlpha < 0.995) ||
        Math.abs(presence - (S.reveal === 'area' && active && dragging < 0 ? 1 : 0)) > 0.002 ||
        (frame.alpha > 0.01 && frame.alpha < 0.99);
      if ((active || settling) && visible && alive) raf = requestAnimationFrame(tick);
      else last = 0;
    }

    function wake() {
      if (raf || !visible || !alive) return;
      last = performance.now();
      raf = requestAnimationFrame(tick);
    }

    function resize() { sizeDirty = true; layoutKey = ''; wake(); }

    /* 坐标一律相对 canvas —— host 只是命中区（比 canvas 矮），
       拿 host 的 rect 换算，字母会整体偏上一截。
       clientX 是视觉像素，除以有效缩放换回 CSS px，才能和字母格子对上：
       不除的话越往右偏差越大，行尾的 C/H 会永远打不中（实测）。 */
    function locate(e) {
      var r = canvas.getBoundingClientRect();
      var z = effScale();
      pointer.x = (e.clientX - r.left) / z;
      pointer.y = (e.clientY - r.top) / z;
    }
    /* 「有几行正被指针压着」直接从 :hover 数，不自己加减计数 ——
       两行相邻时 enter/leave 的先后顺序不保证，手写计数会漏一个；
       :hover 在事件派发前就更新了，读它永远是对的。 */
    function syncHot() {
      hot = document.querySelectorAll('.tt-line:hover').length;
      document.documentElement.classList.toggle('tt-hot', hot > 0);
    }

    function onMove(e) {
      locate(e);
      pointer.inside = true;
      moves++;
      syncHot();
      wake();
    }
    function onLeave() {
      leaves++;
      syncHot();
      if (dragging >= 0) return;
      pointer.inside = false;
      wake();
    }
    function onDown(e) {
      locate(e);
      pointer.inside = true;
      var primary = e.pointerType !== 'mouse' || e.button === 0;
      var idx = primary ? glyphAt(pointer.x, pointer.y) : -1;
      press.x = pointer.x;
      press.y = pointer.y;
      press.time = performance.now();
      press.index = idx;
      if (S.draggable && idx >= 0) {
        dragging = idx;
        grab.x = pointer.x - glyphs[idx].offset.x;
        grab.y = pointer.y - glyphs[idx].offset.y;
        if (host.setPointerCapture) host.setPointerCapture(e.pointerId);
      }
      wake();
    }
    function onUp(e) {
      if (dragging >= 0) {
        dragging = -1;
        if (host.releasePointerCapture) host.releasePointerCapture(e.pointerId);
        var r = canvas.getBoundingClientRect();
        pointer.inside = e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
      }
      if (e.type === 'pointerup' && press.index >= 0 && S.clickKick && !reduce &&
          performance.now() - press.time < 450) {
        var r2 = host.getBoundingClientRect();
        if (Math.hypot(e.clientX - r2.left - press.x, e.clientY - r2.top - press.y) < 6) kick(press.index);
      }
      press.index = -1;
      syncHot();
      wake();
    }

    host.addEventListener('pointermove', onMove, { passive: true });
    host.addEventListener('pointerenter', onMove, { passive: true });
    host.addEventListener('pointerdown', onDown, { passive: true });
    host.addEventListener('pointerup', onUp, { passive: true });
    host.addEventListener('pointercancel', onUp, { passive: true });
    host.addEventListener('pointerleave', onLeave, { passive: true });

    if ('ResizeObserver' in window) new ResizeObserver(resize).observe(host);
    window.addEventListener('resize', resize, { passive: true });
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (entries) {
        visible = entries[0].isIntersecting;
        wake();
      }).observe(host);
    } else {
      visible = true;
    }
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(resize, resize);
    if (document.fonts && document.fonts.load) {
      document.fonts.load(S.weight + ' 64px ' + family(), S.text).then(resize, resize);
    }
    host.__ttWake = wake;
    resize();
    /* 首屏先画一帧，不等到鼠标进来才出现 */
    visible = true;
    wake();
  }

  function mountAll() {
    var list = document.querySelectorAll('[data-techtext]');
    for (var i = 0; i < list.length; i++) mount(list[i]);
  }

  function boot() {
    mountAll();
    /* 切身份时首页会整块重绘，新节点要补挂一次 */
    new MutationObserver(mountAll).observe(document.body, { childList: true, subtree: true });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
