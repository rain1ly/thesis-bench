/* 宽屏等比放大 —— 基准：网页全屏（F11）的 16:9 帧，即 1920×1080 × zoom 1.25。
   缩放同时受宽、高约束：zoom = min(宽÷1536, 高÷864)，保证任何窗口状态下
   「一屏竖向可见的内容量」都和基准帧一致（只看宽度的话，矮窗口会显得挤）。
   F11 全屏（2560×1440）→ ×1.667，整屏是基准图的严格等比放大。
   用 clientWidth/clientHeight（不含滚动条）。悬浮件（便签/准星/toast）不缩。 */
(function () {
  'use strict';
  var BASE_W = 1536;                     // 1920 × 1.25
  var BASE_H = 864;                      // 1080 × 1.25
  function apply() {
    var de = document.documentElement;
    var z = Math.min(de.clientWidth / BASE_W, de.clientHeight / BASE_H, 2.2);
    z = Math.max(1, z);
    de.style.setProperty('--page-zoom', z.toFixed(4));
  }
  window.addEventListener('resize', apply);
  apply();
})();
