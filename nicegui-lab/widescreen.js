/* 宽屏等比放大 —— 基准：1920 视口 × zoom 1.25（用户认可的那张分布图）。
   等价于「有效视口恒为 1536」：zoom = vw / 1536，任何同比例屏都得到与
   基准图相同的版心占比、留白与字号分布。用 clientWidth（不含滚动条）。
   悬浮件（便签球/卡、准星 #tb-cursor、toast）挂 body 坐标系，不缩。 */
(function () {
  'use strict';
  var BASE = 1536;                       // 基准有效视口 = 1920 × 1.25
  function apply() {
    var vw = document.documentElement.clientWidth;
    var z = vw >= BASE ? vw / BASE : 1;  // 不足基准宽不缩（基础版心 1240 本就够放）
    document.documentElement.style.setProperty('--page-zoom', Math.min(z, 2.2).toFixed(4));
  }
  window.addEventListener('resize', apply);
  apply();
})();
