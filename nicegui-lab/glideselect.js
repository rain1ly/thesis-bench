/* GlideSelect —— vue-bits 组件的原生移植（零依赖）
 *
 * 组件本身没有任何 Vue 响应式逻辑：props 进、DOM 出，状态全在闭包里。
 * 所以整段搬到原生 JS 是可行的，几何常数一个没改：
 *   PAD 4 / GAP 1 / MENU_GAP 6，SIZES sm 28·26·12 / md 32·30·13 / lg 44·40·14，
 *   面板 pop 从角落长出来（transform-origin 按 side+align 算），
 *   药丸用 translateY + cubic-bezier(.23,1,.32,1) 滑过去，
 *   按下拖动（scrub）时用 pointer capture 逐行扫，松手即选中。
 *
 * 与 Vue 版的差异只有三处：
 *   1. props 从 data-gs-* 属性读（NiceGUI 侧拼 HTML），而不是 defineProps；
 *   2. 图标换成内联 SVG（原来是 @hugeicons，不再引依赖）；
 *   3. 选中后派发 window 上的 CustomEvent `tb-gs-pick`（detail 带 key/value），
 *      由 NiceGUI 的 element.on 转成服务端事件 —— 这是唯一的对外出口。
 *
 * 用法：<span class="idchip-slot" data-gs-options='[...]' data-gs-value="…"></span>
 *       脚本扫描 [data-gs-options] 自动挂载，不需要业务代码调。
 */
(function () {
  'use strict';

  var doc = document;
  var SIZES = {
    sm: { chip: 28, row: 26, font: 12 },
    md: { chip: 32, row: 30, font: 13 },
    lg: { chip: 44, row: 40, font: 14 }
  };
  var PAD = 4;        // 面板内边距，行高计算要减掉它
  var GAP = 1;        // 行间距
  var MENU_GAP = 6;   // 面板与 chip 的距离

  var CHEV = '<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" ' +
    'stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l6 6 6-6"/></svg>';
  var TICK = '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" ' +
    'stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12.5l5 5L20 6.5"/></svg>';

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function attr(el, name, fallback) {
    var v = el.getAttribute(name);
    return v === null || v === '' ? fallback : v;
  }

  function num(el, name, fallback) {
    var v = parseFloat(attr(el, name, ''));
    return isNaN(v) ? fallback : v;
  }

  function mount(host) {
    if (host.__gsBound) return;
    host.__gsBound = 1;

    var items;
    try {
      items = JSON.parse(attr(host, 'data-gs-options', '[]'));
    } catch (err) {
      items = [];
    }
    if (!items.length) return;

    var cfg = {
      key: attr(host, 'data-gs-key', ''),
      value: attr(host, 'data-gs-value', ''),
      placeholder: attr(host, 'data-gs-placeholder', 'Select…'),
      size: attr(host, 'data-gs-size', 'md'),
      radius: num(host, 'data-gs-radius', 10),
      width: num(host, 'data-gs-width', 176),
      placement: attr(host, 'data-gs-placement', 'bottom'),
      align: attr(host, 'data-gs-align', 'left'),
      pop: num(host, 'data-gs-pop', 180),
      glide: num(host, 'data-gs-glide', 220),
      remember: attr(host, 'data-gs-remember', '1') !== '0',
      tags: attr(host, 'data-gs-tags', '1') !== '0',
      disabled: attr(host, 'data-gs-disabled', '') !== ''
    };

    var S = SIZES[cfg.size] || SIZES.md;
    var step = S.row + GAP;
    var popOut = Math.round((cfg.pop * 2) / 3);
    var current = cfg.value;
    var phase = 'closed';       // closed | open | closing
    var active = null;
    var side = cfg.placement;
    var instant = false;
    var closeTimer = 0;
    var scrub = null;
    var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    host.classList.add('gs-root');
    host.setAttribute('data-size', cfg.size);
    if (cfg.disabled) host.setAttribute('data-disabled', '');
    host.style.setProperty('--gs-radius', cfg.radius + 'px');
    host.style.setProperty('--gs-inner-radius', Math.max(3, cfg.radius - 4) + 'px');
    host.style.setProperty('--gs-chip', S.chip + 'px');
    host.style.setProperty('--gs-row', S.row + 'px');
    host.style.setProperty('--gs-font', S.font + 'px');
    host.style.setProperty('--gs-menu-w', cfg.width + 'px');
    host.style.setProperty('--gs-pop', cfg.pop + 'ms');
    host.style.setProperty('--gs-pop-out', popOut + 'ms');
    host.style.setProperty('--gs-glide', cfg.glide + 'ms');
    host.style.setProperty('--gs-origin', (side === 'bottom' ? 'top' : 'bottom') + ' ' + cfg.align);

    var rowsHtml = items.map(function (it, i) {
      return '<div class="gs-row" role="option" data-index="' + i + '" aria-selected="false" ' +
        'id="' + esc(cfg.key || 'gs') + '-' + i + '">' +
        '<span class="gs-lab">' + esc(it.label) + '</span>' +
        (cfg.tags && it.tag ? '<span class="gs-tag">' + esc(it.tag) + '</span>' : '') +
        '<span class="gs-tick" aria-hidden="true">' + TICK + '</span>' +
        '</div>';
    }).join('');

    host.innerHTML =
      '<button type="button" class="gs-trigger" role="combobox" aria-haspopup="listbox" ' +
      'data-cursor-snap aria-expanded="false" aria-label="' + esc(attr(host, 'data-gs-label', '切换身份')) + '"' +
      (cfg.disabled ? ' disabled' : '') + '>' +
      '<span class="gs-val"></span>' +
      '<span class="gs-chev" aria-hidden="true">' + CHEV + '</span>' +
      '</button>' +
      '<div class="gs-menu" data-state="closed" data-side="' + side + '" data-align="' + cfg.align + '" hidden>' +
      '<div class="gs-list" role="listbox">' +
      '<span class="gs-pill" aria-hidden="true"></span>' + rowsHtml +
      '</div></div>';

    var trigger = host.querySelector('.gs-trigger');
    var label = host.querySelector('.gs-val');
    var chev = host.querySelector('.gs-chev');
    var menu = host.querySelector('.gs-menu');
    var list = host.querySelector('.gs-list');
    var pill = host.querySelector('.gs-pill');
    var rows = [].slice.call(host.querySelectorAll('.gs-row'));

    function selectedIndex() {
      for (var i = 0; i < items.length; i++) {
        if (items[i].value === current) return i;
      }
      return -1;
    }

    function paintValue(swap) {
      var i = selectedIndex();
      label.textContent = i >= 0 ? items[i].label : cfg.placeholder;
      label.classList.toggle('is-empty', i < 0);
      rows.forEach(function (row, k) {
        row.setAttribute('aria-selected', k === i ? 'true' : 'false');
      });
      if (swap) {
        label.classList.remove('swapping');
        void label.offsetWidth;          // 强制回流，动画才能重放
        label.classList.add('swapping');
      }
    }

    function paintActive() {
      if (phase !== 'open') return;
      if (active === null) {
        pill.style.opacity = '0';
        list.removeAttribute('data-live');
        return;
      }
      list.setAttribute('data-live', '');
      var jump = instant || pill.style.opacity !== '1';
      pill.style.transitionDuration = jump ? '0ms, 150ms' : '';
      pill.style.transform = 'translateY(' + active * step + 'px)';
      pill.style.opacity = '1';
      instant = false;
    }

    function open(viaKey) {
      if (cfg.disabled) return;
      clearTimeout(closeTimer);
      instant = true;
      var sel = selectedIndex();
      active = sel >= 0 ? sel : viaKey ? 0 : null;
      menu.hidden = false;
      var r = host.getBoundingClientRect();
      var need = menu.offsetHeight + MENU_GAP;
      side = cfg.placement === 'bottom' && r.bottom + need > window.innerHeight ? 'top'
        : cfg.placement === 'top' && r.top - need < 0 ? 'bottom'
          : cfg.placement;
      menu.setAttribute('data-side', side);
      host.style.setProperty('--gs-origin', (side === 'bottom' ? 'top' : 'bottom') + ' ' + cfg.align);
      menu.style.transitionDuration = instant ? '0ms' : '';
      menu.setAttribute('data-state', 'closed');
      void menu.offsetHeight;            // 让 closed 这一帧生效，再切 open
      menu.setAttribute('data-state', 'open');
      trigger.setAttribute('aria-expanded', 'true');
      pill.style.transition = 'none';
      pill.style.transform = 'translateY(' + Math.max(0, sel) * step + 'px)';
      pill.style.opacity = '0';
      void pill.offsetHeight;
      pill.style.transition = '';
      phase = 'open';
      // 面板打开期间收掉站内准星的四个角括号：它跟药丸一起动，像第二个选择框
      doc.documentElement.classList.add('gs-open');
      paintActive();
    }

    function finish() {
      phase = 'closed';
      menu.hidden = true;
      doc.documentElement.classList.remove('gs-open');
      trigger.setAttribute('aria-expanded', 'false');
      trigger.removeAttribute('aria-activedescendant');
      list.removeAttribute('data-live');
    }

    function close(mode) {
      active = null;
      clearTimeout(closeTimer);
      if (mode === 'instant' || reduce) {
        pill.style.opacity = '0';
        finish();
        return;
      }
      menu.style.transitionDuration = '';
      menu.setAttribute('data-state', 'closed');
      pill.style.opacity = '0';
      phase = 'closing';
      closeTimer = setTimeout(finish, popOut + 20);
    }

    function pick(i, viaKey) {
      var it = items[i];
      if (!it) {
        close('instant');
        return;
      }
      if (it.value !== current) {
        current = it.value;
        paintValue(!viaKey);      // 键盘选中不放 blur 动画（组件也是这么分的）
        host.dispatchEvent(new CustomEvent('tb-gs-pick', {
          bubbles: true,
          detail: { key: cfg.key, value: it.value, label: it.label, tag: it.tag || '' }
        }));
      }
      close('instant');
      // 只有键盘选中才把焦点交回 chip。鼠标点完再 focus() 会被浏览器判成
      // 「键盘聚焦」，于是那个红框一直挂着（:focus-visible 为真）——
      // 鼠标本来就落在 chip 上，不需要这一步。
      if (viaKey) {
        try {
          trigger.focus({ preventScroll: true });
        } catch (err) {
          trigger.focus();
        }
      }
    }

    /* ── 键盘：和组件一致（Enter/Space/↑↓/Home/End/Esc/Tab/首字母跳转） */
    function onKey(e) {
      var k = e.key;
      var n = items.length;
      var sel = selectedIndex();
      var cur = active === null ? Math.max(0, sel) : active;
      if (phase !== 'open') {
        if (k === 'Enter' || k === ' ' || k === 'ArrowDown' || k === 'ArrowUp') {
          e.preventDefault();
          open(true);
        }
        return;
      }
      var go = function (i) {
        e.preventDefault();
        instant = true;
        active = Math.min(n - 1, Math.max(0, i));
        paintActive();
        trigger.setAttribute('aria-activedescendant', esc(cfg.key || 'gs') + '-' + active);
      };
      if (k === 'ArrowDown' || k === 'ArrowUp') {
        go(active === null ? cur : cur + (k === 'ArrowDown' ? 1 : -1));
      } else if (k === 'Home' || k === 'End') {
        go(k === 'Home' ? 0 : n - 1);
      } else if (k === 'Enter' || k === ' ') {
        e.preventDefault();
        pick(cur, true);
      } else if (k === 'Escape' || k === 'Tab') {
        if (k === 'Escape') e.preventDefault();
        close('instant');
      } else if (k.length === 1 && !e.metaKey && !e.ctrlKey && !e.altKey) {
        var c = k.toLowerCase();
        for (var d = 1; d <= n; d++) {
          var idx = (cur + d) % n;
          if (items[idx].label.toLowerCase().indexOf(c) === 0) {
            go(idx);
            break;
          }
        }
      }
    }

    /* ── 指针：按下打开/收起，面板内拖动逐行扫，松手即选中 */
    function onTriggerDown(e) {
      if (e.button !== 0 || cfg.disabled) return;
      // 不主动 focus()：pointerdown 的默认行为已经让按钮拿到焦点，
      // 手写 focus() 会让 Chrome 把这次聚焦记为键盘聚焦，chip 上一直挂着红框。
      if (phase === 'open') close('pop');
      else open(false);
    }

    function rowAt(clientY) {
      if (!scrub) return null;
      /* step 是 CSS 像素（设计行高），clientY/scrub.top 是视觉像素（含 zoom）——
         不除回有效缩放，索引被放大 zoom 倍：点学生行落到老师行、
         点老师行直接超出列表（缩放档实测）。视觉宽/布局宽反推有效缩放。 */
      var r = host.getBoundingClientRect();
      var z = host.offsetWidth > 0 ? r.width / host.offsetWidth : 1;
      var y = (clientY - scrub.top) / z;
      var i = Math.floor((y - PAD) / step);
      return i >= 0 && i < items.length ? i : null;
    }

    function onListOver(e) {
      if (e.pointerType === 'touch' || scrub) return;
      var row = e.target.closest ? e.target.closest('.gs-row') : null;
      if (!row) return;
      var i = Number(row.getAttribute('data-index'));
      if (i !== active) {
        active = i;
        paintActive();
      }
    }

    function onListDown(e) {
      if (scrub) return;
      try {
        list.setPointerCapture(e.pointerId);
      } catch (err) {
        /* 没有 capture 也能用，只是拖出面板就断 */
      }
      scrub = { id: e.pointerId, top: list.getBoundingClientRect().top };
      instant = true;
      active = rowAt(e.clientY);
      paintActive();
    }

    function onListMove(e) {
      if (!scrub || scrub.id !== e.pointerId) return;
      var i = rowAt(e.clientY);
      if (i !== active) {
        active = i;
        paintActive();
      }
    }

    function onListUp(e) {
      if (!scrub || scrub.id !== e.pointerId) return;
      var i = e.type === 'pointerup' ? rowAt(e.clientY) : null;
      scrub = null;
      if (i !== null) pick(i, false);
      else if (!cfg.remember) {
        active = null;
        paintActive();
      }
    }

    function onListLeave() {
      if (!scrub && !cfg.remember) {
        active = null;
        paintActive();
      }
    }

    function onDocDown(e) {
      if (phase === 'closed') return;
      if (!host.contains(e.target)) close('pop');
    }

    trigger.addEventListener('pointerdown', onTriggerDown);
    trigger.addEventListener('keydown', onKey);
    list.addEventListener('pointerover', onListOver);
    list.addEventListener('pointerdown', onListDown);
    list.addEventListener('pointermove', onListMove);
    list.addEventListener('pointerup', onListUp);
    list.addEventListener('pointercancel', onListUp);
    list.addEventListener('lostpointercapture', onListUp);
    list.addEventListener('pointerleave', onListLeave);
    label.addEventListener('animationend', function () {
      label.classList.remove('swapping');
    });
    doc.addEventListener('pointerdown', onDocDown, true);

    paintValue(false);
    host.__gs = {
      open: function () { open(true); },
      close: function () { close('instant'); },
      value: function () { return current; }
    };
  }

  function mountAll() {
    var n = 0;
    doc.querySelectorAll('[data-gs-options]').forEach(function (el) {
      if (el.__gsBound) return;
      mount(el);
      if (el.__gsBound) n++;
    });
    return n;
  }

  window.TBGlide = { mount: mount, mountAll: mountAll };
  if (doc.readyState !== 'loading') mountAll();
  else doc.addEventListener('DOMContentLoaded', mountAll);
})();
