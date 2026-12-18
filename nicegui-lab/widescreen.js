/* 宽屏等比放大 —— 缩放值按视口动态计算。
   目标：任何宽屏上版心视觉宽 = 视口 − 360（两侧各约 180），观感与 1920 屏一致。
   zoom = (vw − 360) / 1240，夹在 [1, 1.8]；只对 ≥1600 生效（theme.css 消费 --page-zoom）。
   悬浮件（便签球/卡、准星、toast）在 body 坐标系，不缩。 */
(function () {
  'use strict';
  function apply() {
    var vw = window.innerWidth;
    var z = vw >= 1600 ? Math.min(1.8, Math.max(1, (vw - 360) / 1240)) : 1;
    document.documentElement.style.setProperty('--page-zoom', z.toFixed(3));
  }
  window.addEventListener('resize', apply);
  apply();
})();
