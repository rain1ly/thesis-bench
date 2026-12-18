/* 宽屏等比放大 —— 缩放值按视口动态计算。
   用 documentElement.clientWidth（不含竖向滚动条）算，否则版心溢出十几像素
   会顶出一条横向滚动条。zoom = (可用宽 − 360) / 1240，夹在 [1, 1.5]；
   1.5 是观感上限：再大字太壮、一屏竖向内容太少。只对 ≥1600 生效。
   悬浮件（便签球/卡、准星、toast）在 body 坐标系，不缩。 */
(function () {
  'use strict';
  function apply() {
    var vw = document.documentElement.clientWidth;
    var z = vw >= 1600 ? Math.min(1.5, Math.max(1, (vw - 360) / 1240)) : 1;
    document.documentElement.style.setProperty('--page-zoom', z.toFixed(3));
  }
  window.addEventListener('resize', apply);
  apply();
})();
