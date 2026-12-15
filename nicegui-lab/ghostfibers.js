/* GhostFibers —— vue-bits 组件的原生移植（WebGL2，零依赖）
 *
 * 组件的全部工作都在 setup() 里：props 进、WebGL 出，没有响应式。
 * 整段搬成原生 JS，常数一个没改（CAMERA 7.5 / FOV 0.56 / RIBBON_LENGTH 24 /
 * 5 级 bloom / INTRO 2.6s / MAX_RENDER_DIM 2400）。
 *
 * 与 Vue 版的差异只有两处：
 *   1. props 换成下面 CONFIG 对象（挂载即定，不做响应式）；
 *   2. 不再由业务方摆容器：自己建一个全页固定 canvas（#gf-bg），
 *      z-index: -1 —— 垫在 body 纸底之上、所有内容之下，卡片留白处透出纤维。
 *
 * lightMode=true：lightMode 分支把纤维画成「墨」——输出 (color*ink, ink)，
 * 背景透明，纸底透出来，纤维像纸上洇开的灰点。
 * 配色刻意用暖灰而不是红：红是这套界面唯一的信号色，背景不能抢。
 *
 * 调参就在 CONFIG 里，改完重启生效（theme.css/fx.js 同一套规矩）。 */

(function () {
  'use strict';

  /* ── 调参处 ─────────────────────────────────────────────────── */
  var CONFIG = {
    glowColor: '#8F8778',      // 纤维主色：暖灰（加深一档，肉眼可见）
    lineColor: '#8C8271',      // 折痕/亮点：再深一档的灰
    secondaryColor: '#A59D8E', // 渐变过渡色
    gradient: 'depth',         // 按远近混色
    layers: 3,                 // 三条纤维带
    waves: 1,                  // 起伏
    twist: 1.2,
    threads: 72,               // 每条带的纤维数
    density: 1.0,              // 每根纤维的点数
    thickness: 1.15,
    fiberStyle: 'dots',
    tips: 0,
    speed: 0.35,               // 比默认慢：背景要静
    flow: 0.3,
    rollSpeed: 0.1,
    perspective: 0.65,
    depthOfField: 0.85,
    particles: 0.35,           // 尘埃少一点
    sparkle: 0.3,
    glow: 0,                   // lightMode 不走 bloom，这里只是保险
    brightness: 1.25,          // 整体亮度：肉眼可见的一档
    vignette: 0.3,             // 边缘淡出收窄，可见范围更大
    grain: 0.05,
    mouseInteraction: true,    // 视线跟鼠标轻微偏转 + 悬停聚焦
    hoverEffect: 'focus',
    mouseStrength: 0.8,
    pulseOnClick: true,        // 点空白处，一道光沿纤维跑过去
    intro: true,
    lightMode: true,           // 关键：浅色墨点模式
    dpr: 2
  };
  /* ───────────────────────────────────────────────────────────── */

  var MAX_RENDER_DIM = 2400;
  var BLOOM_LEVELS = 5;
  var INTRO_SECONDS = 2.6;
  var CAMERA = 7.5;
  var FOV = 0.56;
  var RIBBON_LENGTH = 24;
  var HOVER_EFFECTS = { focus: 0, part: 1, none: 2 };
  var FIBER_STYLES = { dots: 0, dashes: 0.45, lines: 1 };
  var GRADIENTS = { depth: 0, along: 1, across: 2 };
  var RIBBON_TINT = [0, 0.75, 0.35];
  var PLACEMENTS = [
    [0, 0, 0, 0],
    [1.9, -4.6, -0.08, 2.4],
    [-1.05, 2.0, 0.12, 4.1]
  ];
  var RIBBON_GAIN = [1, 0.5, 0.55];
  var DEG = Math.PI / 180;
  var FOCAL = 1 / (2 * Math.tan(FOV / 2));

  var HEADER = '#version 300 es\nprecision highp float;\n';

  var SHAPE = '\nuniform float uTime;\nuniform float uTwist;\nuniform float uRoll;\nuniform float uWaves;\nuniform float uWidth;\nuniform float uRibbon;\nuniform mat3 uOrient;\nuniform float uScale;\nuniform vec4 uPlace;\nuniform float uVolume;\n\nfloat hash11(float n) {\n  return fract(sin(n * 91.3458) * 47453.5453);\n}\n\nvec3 centerLocal(float s) {\n  float t = uTime;\n  float ph = uPlace.w;\n  float x = s * ' + RIBBON_LENGTH.toFixed(1) + ';\n  float y = uWaves * (0.52 * sin(x * 0.43 + t * 0.31 + ph) + 0.26 * sin(x * 0.79 - t * 0.23 + 1.3 + ph * 0.7)) + uPlace.x + x * uPlace.z;\n  float z = uWaves * 0.65 * sin(x * 0.33 + t * 0.19 + 0.7 + ph * 1.3) + uPlace.y;\n  return vec3(x, y, z);\n}\n\nfloat twistAt(float s, float layer) {\n  float x = s * ' + RIBBON_LENGTH.toFixed(1) + ';\n  return uTwist * 0.483 * x + uRoll + uPlace.w * 0.6 + layer * uVolume * 0.42 + 0.5 * sin(x * 0.26 + uTime * 0.27 + uPlace.w);\n}\n\nvec3 ribbonPoint(float s, float v, float n, float layer, out vec3 normal) {\n  vec3 c0 = centerLocal(s);\n  vec3 c1 = centerLocal(s + 0.004);\n  vec3 tangent = normalize(c1 - c0);\n  vec3 up = vec3(0.0, 1.0, 0.0);\n  vec3 n0 = normalize(up - tangent * dot(up, tangent));\n  vec3 b0 = cross(tangent, n0);\n  float th = twistAt(s, layer);\n  vec3 across = cos(th) * n0 + sin(th) * b0;\n  vec3 sheet = -sin(th) * n0 + cos(th) * b0;\n  float halfWidth = uWidth * (0.78 + 0.22 * cos(s * 3.14159));\n  vec3 local = c0 + across * v * halfWidth + sheet * (n + layer * uVolume * 0.16) * halfWidth;\n  normal = uOrient * sheet;\n  return uOrient * (local * uScale);\n}\n';

  var DOT_VERTEX = HEADER + SHAPE + '\nuniform mat4 uViewProj;\nuniform vec3 uEye;\nuniform vec2 uViewport;\nuniform float uDpr;\nuniform float uFibers;\nuniform float uDots;\nuniform float uFlow;\nuniform float uSize;\nuniform float uFocus;\nuniform float uDof;\nuniform float uMaxCoc;\nuniform float uFocal;\nuniform float uIntro;\nuniform vec4 uPulse;\nuniform vec4 uHover;\nuniform float uPart;\nuniform float uDotLength;\nuniform float uSparkle;\nuniform float uDepthSpread;\nuniform float uGain;\nuniform float uTips;\nuniform float uTint;\nuniform float uGradient;\nuniform float uFold;\n\nout vec2 vLocal;\nout float vRadius;\nout float vSegment;\nout vec3 vLight;\nout float vTint;\n\nvec3 project(vec3 world, out float depth) {\n  vec4 clip = uViewProj * vec4(world, 1.0);\n  depth = clip.w;\n  vec2 ndc = clip.xy / clip.w;\n  return vec3((ndc * 0.5 + 0.5) * uViewport, clip.w);\n}\n\nvec2 part(vec2 px) {\n  if (uPart <= 0.0 || uHover.w <= 0.0) return px;\n  vec2 away = px - uHover.xy;\n  float dist = length(away);\n  float radius = uHover.z;\n  float push = uPart * uHover.w * radius * 0.55 * exp(-dist * dist / (radius * radius));\n  return px + away / max(dist, 1e-3) * push * smoothstep(0.0, radius * 0.25, dist);\n}\n\nvoid main() {\n  int perFiber = int(uDots);\n  int fiber = gl_InstanceID / perFiber;\n  int bead = gl_InstanceID - fiber * perFiber;\n  float fi = float(fiber);\n  float fk = float(bead);\n\n  float seed = hash11(fi * 1.731 + uRibbon * 17.0);\n  float s = fract((fk + uFlow + seed * uDots) / uDots) - 0.5;\n  float sNext = s + 1.0 / uDots;\n  float layer = mod(fi, 3.0) - 1.0;\n  float slot = floor(fi / 3.0);\n  float perLayer = max(floor(uFibers / 3.0), 1.0);\n  float v = ((slot + 0.5) / perLayer) * 2.0 - 1.0 + (hash11(fi * 3.113 + 4.0) - 0.5) * (1.6 / perLayer) + layer * 0.12 / perLayer;\n  float depthOffset = (hash11(fi * 7.919 + 2.0) - 0.5) * uDepthSpread * (0.35 + 6.0 * s * s);\n\n  vec3 normal;\n  vec3 world = ribbonPoint(s, v, depthOffset, layer, normal);\n  vec3 nextNormal;\n  vec3 nextWorld = ribbonPoint(sNext, v, depthOffset, layer, nextNormal);\n\n  float depth;\n  vec3 p0 = project(world, depth);\n  float nextDepth;\n  vec3 p1 = project(nextWorld, nextDepth);\n  vec2 px = part(p0.xy);\n  vec2 pxNext = part(p1.xy);\n\n  float baseRadius = max(0.5 * uSize * uDpr * uFocal / max(depth, 0.1), 0.45);\n  float coc = min(uDof * abs(1.0 - uFocus / max(depth, 0.1)) * uViewport.y * 0.035, uMaxCoc * uDpr);\n  float radius = baseRadius + coc;\n  float spill = max(10.0 * uDpr, baseRadius);\n  float energy = pow(baseRadius / min(radius, spill), 1.25) * pow(min(1.0, spill / radius), 2.0);\n\n  vec3 toEye = normalize(uEye - world);\n  float facing = abs(dot(normalize(normal), toEye));\n  float focalPx = uViewport.y * ' + FOCAL.toFixed(5) + ' / max(depth, 0.1);\n  float widthPx = 2.0 * uWidth * uScale * focalPx;\n  float stack = (widthPx * facing + 2.0 * baseRadius) / (widthPx + 2.0 * baseRadius);\n  float spacingFace = length(nextWorld - world) * focalPx;\n  float trail = (length(p1.xy - p0.xy) + 2.0 * baseRadius) / (spacingFace + 2.0 * baseRadius);\n  float crowd = sqrt(clamp(stack * trail, 0.002, 1.0));\n  float fold = pow(1.0 - facing, 6.0) * uFold;\n  float endFade = smoothstep(0.5, 0.4, abs(s)) * smoothstep(1.6, 4.2, depth);\n  float tipEnd = mix(0.6, 0.06 + 0.26 * hash11(fi * 9.137 + uPlace.w * 3.0), uTips);\n  float tip = exp(-pow((s - tipEnd) / 0.0065, 2.0)) * uTips;\n  endFade *= smoothstep(tipEnd + 0.003, tipEnd - 0.001, s);\n  float appear = smoothstep(0.0, 0.12, uIntro * 1.3 - (s + 0.5) - seed * 0.12);\n  float twinklePhase = hash11(fi * 13.7 + fk * 0.917 + uRibbon * 3.0);\n  float twinkle = pow(max(sin(uTime * (1.2 + 2.6 * twinklePhase) * 3.0 + twinklePhase * 61.0), 0.0), 36.0) * uSparkle * (1.0 - 0.85 * uDotLength);\n  float pulseGap = abs(s - uPulse.x) - uPulse.y * 0.42;\n  float pulse = uPulse.z * exp(-pulseGap * pulseGap / 0.0018) * (abs(uPulse.w - uRibbon) < 0.5 ? 1.0 : 0.35);\n  float strength = mix(0.45, 1.0, hash11(fi * 5.37 + 1.0)) * mix(1.0, 0.72, abs(layer) * uVolume);\n  float intensity = energy * crowd * strength * endFade * appear * 0.8 * uGain * (1.0 + fold * 7.0 + twinkle * 5.0 + pulse * 4.0 + tip * 7.0);\n  float highlight = clamp(fold * 0.55 + twinkle + pulse + tip, 0.0, 1.0);\n\n  vec2 segment = (pxNext - px) * uDotLength;\n  float segmentLength = length(segment);\n  intensity *= mix(1.0, (2.0 * radius) / (segmentLength + 2.0 * radius) * 1.6, uDotLength);\n  vec2 axis = segmentLength > 1e-3 ? segment / segmentLength : vec2(1.0, 0.0);\n  vec2 perp = vec2(-axis.y, axis.x);\n  vec2 corner = vec2(gl_VertexID == 1 || gl_VertexID == 3 ? 1.0 : 0.0, gl_VertexID >= 2 ? 1.0 : 0.0);\n  float along = mix(-radius, segmentLength + radius, corner.x);\n  float across = mix(-radius, radius, corner.y);\n  vec2 position = px + axis * along + perp * across;\n\n  vLocal = vec2(along, across);\n  vRadius = radius;\n  vSegment = segmentLength;\n  vLight = vec3(intensity, highlight, coc / max(radius, 1e-3));\n  float depthTint = clamp(uTint + smoothstep(uFocus, uFocus + 5.0, depth) * 0.5, 0.0, 1.0);\n  vTint = uGradient < 0.5 ? depthTint : uGradient < 1.5 ? smoothstep(-0.42, 0.42, s) : clamp(v * 0.5 + 0.5, 0.0, 1.0);\n  if (intensity < 0.0005) position = vec2(-1e4);\n  gl_Position = vec4(position / uViewport * 2.0 - 1.0, 0.0, 1.0);\n}';

  var DUST_VERTEX = HEADER + '\nuniform mat4 uViewProj;\nuniform vec2 uViewport;\nuniform float uDpr;\nuniform float uTime;\nuniform float uSize;\nuniform float uFocus;\nuniform float uDof;\nuniform float uMaxCoc;\nuniform float uFocal;\nuniform float uIntro;\nuniform float uSparkle;\nuniform float uScale;\nuniform float uGradient;\nuniform float uGain;\n\nout vec2 vLocal;\nout float vRadius;\nout float vSegment;\nout vec3 vLight;\nout float vTint;\n\nfloat hash11(float n) {\n  return fract(sin(n * 91.3458) * 47453.5453);\n}\n\nvoid main() {\n  float id = float(gl_InstanceID);\n  vec3 seed = vec3(hash11(id * 1.37 + 0.3), hash11(id * 2.91 + 1.7), hash11(id * 4.17 + 2.9));\n  vec3 box = vec3(9.0, 5.4, 6.0);\n  vec3 p = (seed - 0.5) * box;\n  p.z -= 0.6;\n  p += 0.18 * vec3(sin(uTime * 0.21 + seed.x * 40.0), sin(uTime * 0.17 + seed.y * 40.0), sin(uTime * 0.13 + seed.z * 40.0));\n  p *= mix(1.0, uScale, 0.5);\n  vec4 clip = uViewProj * vec4(p, 1.0);\n  float depth = clip.w;\n  vec2 px = (clip.xy / clip.w * 0.5 + 0.5) * uViewport;\n  float size = uSize * mix(0.5, 1.4, hash11(id * 7.7));\n  float baseRadius = max(0.5 * size * uDpr * uFocal / max(depth, 0.1), 0.45);\n  float coc = min(uDof * abs(1.0 - uFocus / max(depth, 0.1)) * uViewport.y * 0.035, uMaxCoc * uDpr * 1.6);\n  float radius = baseRadius + coc;\n  float spill = max(10.0 * uDpr, baseRadius);\n  float energy = pow(baseRadius / min(radius, spill), 0.9) * pow(min(1.0, spill / radius), 2.0);\n  float twinkle = pow(max(sin(uTime * (0.8 + 1.6 * seed.y) * 2.0 + seed.z * 50.0), 0.0), 8.0);\n  float intensity = energy * (0.35 + 0.65 * twinkle) * mix(0.4, 1.0, seed.x) * smoothstep(0.3, 1.0, uIntro) * (depth > 0.2 ? 1.0 : 0.0);\n  vec2 corner = vec2(gl_VertexID == 1 || gl_VertexID == 3 ? 1.0 : 0.0, gl_VertexID >= 2 ? 1.0 : 0.0) * 2.0 - 1.0;\n  vec2 position = px + corner * radius;\n  vLocal = corner * radius;\n  vRadius = radius;\n  vSegment = 0.0;\n  vLight = vec3(intensity * 0.8 * uGain, 0.3 + 0.6 * twinkle * uSparkle, coc / max(radius, 1e-3));\n  vTint = uGradient < 0.5 ? 0.45 + 0.55 * seed.y : seed.y;\n  gl_Position = vec4(position / uViewport * 2.0 - 1.0, 0.0, 1.0);\n}';

  var DOT_FRAGMENT = HEADER + '\nuniform vec3 uGlowColor;\nuniform vec3 uLineColor;\nuniform vec3 uSecondaryColor;\nin vec2 vLocal;\nin float vRadius;\nin float vSegment;\nin vec3 vLight;\nin float vTint;\nout vec4 outColor;\nvoid main() {\n  float along = clamp(vLocal.x, 0.0, vSegment);\n  float d = length(vec2(vLocal.x - along, vLocal.y));\n  float rho = d / max(vRadius, 1e-3);\n  if (rho > 1.0) discard;\n  float soft = clamp(2.6 / max(vRadius, 1e-3), 0.14, 1.0);\n  float disk = 1.0 - smoothstep(1.0 - soft, 1.0, rho);\n  float bokeh = disk * (0.94 + 0.08 * smoothstep(0.55, 0.95, rho));\n  float core = exp(-rho * rho * 3.2);\n  float shape = mix(core, bokeh, smoothstep(0.25, 0.7, vLight.z));\n  vec3 color = mix(mix(uGlowColor, uSecondaryColor, vTint), uLineColor, vLight.y);\n  outColor = vec4(color * shape * vLight.x, shape * vLight.x);\n}';

  var FULLSCREEN = HEADER + '\nout vec2 vUv;\nvoid main() {\n  vec2 p = vec2(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0);\n  vUv = p * 0.5 + 0.5;\n  gl_Position = vec4(p, 0.0, 1.0);\n}';

  var BRIGHT_FRAGMENT = HEADER + '\nuniform sampler2D uSource;\nuniform vec2 uTexel;\nin vec2 vUv;\nout vec4 outColor;\nvec3 pick(vec2 uv) {\n  vec3 c = texture(uSource, uv).rgb;\n  float peak = max(max(c.r, c.g), c.b);\n  return c * smoothstep(0.35, 1.2, peak);\n}\nvoid main() {\n  vec2 o = uTexel;\n  vec3 c = pick(vUv + vec2(-o.x, -o.y)) + pick(vUv + vec2(o.x, -o.y)) + pick(vUv + vec2(-o.x, o.y)) + pick(vUv + vec2(o.x, o.y));\n  outColor = vec4(c * 0.25, 1.0);\n}';

  var DOWN_FRAGMENT = HEADER + '\nuniform sampler2D uSource;\nuniform vec2 uTexel;\nin vec2 vUv;\nout vec4 outColor;\nvoid main() {\n  vec2 o = uTexel;\n  vec3 c = texture(uSource, vUv).rgb * 4.0;\n  c += texture(uSource, vUv + vec2(-o.x, -o.y)).rgb;\n  c += texture(uSource, vUv + vec2(o.x, -o.y)).rgb;\n  c += texture(uSource, vUv + vec2(-o.x, o.y)).rgb;\n  c += texture(uSource, vUv + vec2(o.x, o.y)).rgb;\n  outColor = vec4(c / 8.0, 1.0);\n}';

  var UP_FRAGMENT = HEADER + '\nuniform sampler2D uSource;\nuniform vec2 uTexel;\nin vec2 vUv;\nout vec4 outColor;\nvoid main() {\n  vec2 o = uTexel;\n  vec3 c = texture(uSource, vUv + vec2(-o.x * 2.0, 0.0)).rgb;\n  c += texture(uSource, vUv + vec2(-o.x, o.y)).rgb * 2.0;\n  c += texture(uSource, vUv + vec2(0.0, o.y * 2.0)).rgb;\n  c += texture(uSource, vUv + vec2(o.x, o.y)).rgb * 2.0;\n  c += texture(uSource, vUv + vec2(o.x * 2.0, 0.0)).rgb;\n  c += texture(uSource, vUv + vec2(o.x, -o.y)).rgb * 2.0;\n  c += texture(uSource, vUv + vec2(0.0, -o.y * 2.0)).rgb;\n  c += texture(uSource, vUv + vec2(-o.x, -o.y)).rgb * 2.0;\n  outColor = vec4(c / 12.0, 1.0);\n}';

  var COMPOSITE_FRAGMENT = HEADER + '\nuniform sampler2D uScene;\nuniform sampler2D uBloom;\nuniform float uGlow;\nuniform float uBrightness;\nuniform float uLightMode;\nuniform float uGrain;\nuniform float uVignette;\nuniform float uFrame;\nuniform vec2 uView;\nuniform float uDpr;\nin vec2 vUv;\nout vec4 outColor;\n\nfloat hash(vec2 p) {\n  vec3 q = fract(vec3(p.xyx) * 0.1031);\n  q += dot(q, q.yzx + 33.33);\n  return fract((q.x + q.y) * q.z);\n}\n\nfloat smoother(float x) {\n  x = clamp(x, 0.0, 1.0);\n  return x * x * x * (x * (x * 6.0 - 15.0) + 10.0);\n}\n\nvoid main() {\n  vec4 scene = texture(uScene, vUv);\n  vec3 bloom = texture(uBloom, vUv).rgb;\n  vec3 light = (scene.rgb + bloom * uGlow) * uBrightness;\n  float reach = max(uVignette * 0.3, 1e-4);\n  float mask = uVignette > 0.0 ? smoother(vUv.x / reach) * smoother((1.0 - vUv.x) / reach) * smoother(vUv.y / reach) * smoother((1.0 - vUv.y) / reach) : 1.0;\n  vec2 cell = floor(vUv * uView / max(uDpr, 1.0));\n  float grain = hash(cell + uFrame * 17.31) + hash(cell * 1.31 + uFrame * 3.7 + 9.1) - 1.0;\n  if (uLightMode > 0.5) {\n    float amount = scene.a * uBrightness;\n    float ink = (1.0 - exp(-amount * 1.5)) * mask;\n    ink = clamp(ink * (1.0 + grain * uGrain * 2.0), 0.0, 1.0);\n    vec3 hue = clamp(scene.rgb / max(scene.a, 1e-4), 0.0, 1.0);\n    vec3 tone = hue * mix(1.0, 0.72, clamp(amount * 0.35, 0.0, 1.0));\n    outColor = vec4(tone * ink, ink);\n    return;\n  }\n  vec3 color = (1.0 - exp(-light * 1.25)) * mask;\n  float peak = max(color.r, max(color.g, color.b));\n  color = max(color + grain * uGrain * (0.25 + 0.75 * sqrt(peak)), 0.0);\n  outColor = vec4(color, max(color.r, max(color.g, color.b)));\n}';

  var SHAPE_UNIFORMS = ['uTime', 'uTwist', 'uRoll', 'uWaves', 'uWidth', 'uRibbon', 'uOrient', 'uScale', 'uPlace', 'uVolume'];
  var DOT_UNIFORMS = SHAPE_UNIFORMS.concat(['uViewProj', 'uEye', 'uViewport', 'uDpr', 'uFibers', 'uDots', 'uFlow', 'uSize', 'uFocus', 'uDof', 'uMaxCoc', 'uFocal', 'uIntro', 'uPulse', 'uHover', 'uPart', 'uDotLength', 'uSparkle', 'uDepthSpread', 'uGain', 'uTips', 'uTint', 'uGradient', 'uFold', 'uGlowColor', 'uLineColor', 'uSecondaryColor']);
  var DUST_UNIFORMS = ['uViewProj', 'uViewport', 'uDpr', 'uTime', 'uSize', 'uFocus', 'uDof', 'uMaxCoc', 'uFocal', 'uIntro', 'uSparkle', 'uScale', 'uGradient', 'uGain', 'uGlowColor', 'uLineColor', 'uSecondaryColor'];
  var PASS_UNIFORMS = ['uSource', 'uTexel'];
  var COMPOSITE_UNIFORMS = ['uScene', 'uBloom', 'uGlow', 'uBrightness', 'uLightMode', 'uGrain', 'uVignette', 'uFrame', 'uView', 'uDpr'];

  function clampN(v, lo, hi) { return Math.min(hi, Math.max(lo, v)); }

  function compile(gl, type, source) {
    var shader = gl.createShader(type);
    if (!shader) return null;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (gl.getShaderParameter(shader, gl.COMPILE_STATUS)) return shader;
    gl.deleteShader(shader);
    return null;
  }

  function link(gl, vs, fs, names) {
    var vertex = compile(gl, gl.VERTEX_SHADER, vs);
    var fragment = compile(gl, gl.FRAGMENT_SHADER, fs);
    var program = gl.createProgram();
    if (!vertex || !fragment || !program) return null;
    gl.attachShader(program, vertex);
    gl.attachShader(program, fragment);
    gl.linkProgram(program);
    gl.deleteShader(vertex);
    gl.deleteShader(fragment);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) { gl.deleteProgram(program); return null; }
    var uniforms = {};
    names.forEach(function (n) { uniforms[n] = gl.getUniformLocation(program, n); });
    return { program: program, uniforms: uniforms };
  }

  function frustum(fov, aspect, near, far) {
    var f = 1 / Math.tan(fov / 2);
    var nf = 1 / (near - far);
    return [f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0];
  }

  function multiply(a, b) {
    var out = new Array(16);
    for (var col = 0; col < 4; col++) for (var row = 0; row < 4; row++) {
      out[col * 4 + row] = a[row] * b[col * 4] + a[4 + row] * b[col * 4 + 1] + a[8 + row] * b[col * 4 + 2] + a[12 + row] * b[col * 4 + 3];
    }
    return out;
  }

  function orientation(yaw, pitch, roll) {
    var cy = Math.cos(yaw), sy = Math.sin(yaw);
    var cp = Math.cos(pitch), sp = Math.sin(pitch);
    var cr = Math.cos(roll), sr = Math.sin(roll);
    var ry = [cy, 0, -sy, 0, 1, 0, sy, 0, cy];
    var rx = [1, 0, 0, 0, cp, sp, 0, -sp, cp];
    var rz = [cr, sr, 0, -sr, cr, 0, 0, 0, 1];
    function mul(a, b) {
      var out = new Array(9);
      for (var col = 0; col < 3; col++) for (var row = 0; row < 3; row++) {
        out[col * 3 + row] = a[row] * b[col * 3] + a[3 + row] * b[col * 3 + 1] + a[6 + row] * b[col * 3 + 2];
      }
      return out;
    }
    return mul(rz, mul(rx, ry));
  }

  function applyMat3(m, v) {
    return [m[0] * v[0] + m[3] * v[1] + m[6] * v[2],
            m[1] * v[0] + m[4] * v[1] + m[7] * v[2],
            m[2] * v[0] + m[5] * v[1] + m[8] * v[2]];
  }

  function setup(container, canvas, CONF) {
    var gl = canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false, depth: false, stencil: false });
    if (!container || !canvas || !gl) return undefined;

    var s = {
      glowColor: String(CONF.glowColor),
      lineColor: CONF.lineColor ? String(CONF.lineColor) : '',
      secondaryColor: CONF.secondaryColor ? String(CONF.secondaryColor) : '',
      gradient: GRADIENTS[CONF.gradient] !== undefined ? GRADIENTS[CONF.gradient] : 0,
      speed: Math.max(0, CONF.speed),
      scale: clampN(CONF.scale || 1, 0.3, 3),
      rotation: (CONF.rotation === undefined ? 18 : CONF.rotation) * DEG,
      rollSpeed: CONF.rollSpeed,
      layers: clampN(Math.round(CONF.layers), 1, 3),
      waves: Math.max(0, CONF.waves),
      twist: Math.max(0, CONF.twist),
      threads: clampN(Math.round(CONF.threads), 6, 180),
      volume: clampN(CONF.volume === undefined ? 0.7 : CONF.volume, 0, 2),
      spread: clampN(CONF.spread || 1, 0.2, 3),
      density: clampN(CONF.density || 1, 0.2, 3),
      thickness: clampN(CONF.thickness || 1, 0.2, 4),
      flow: CONF.flow,
      dotLength: FIBER_STYLES[CONF.fiberStyle] !== undefined ? FIBER_STYLES[CONF.fiberStyle] : 0,
      tips: clampN(CONF.tips || 0, 0, 1),
      foldGlow: clampN(CONF.foldGlow === undefined ? 1 : CONF.foldGlow, 0, 3),
      perspective: clampN(CONF.perspective === undefined ? 0.65 : CONF.perspective, 0, 1),
      depthOfField: clampN(CONF.depthOfField === undefined ? 0.85 : CONF.depthOfField, 0, 2),
      focusDepth: clampN(CONF.focusDepth || 0, -1, 1),
      particles: clampN(CONF.particles === undefined ? 0.5 : CONF.particles, 0, 2),
      sparkle: clampN(CONF.sparkle === undefined ? 0.5 : CONF.sparkle, 0, 2),
      glow: Math.max(0, CONF.glow === undefined ? 0.8 : CONF.glow),
      brightness: Math.max(0, CONF.brightness === undefined ? 1 : CONF.brightness),
      vignette: clampN(CONF.vignette === undefined ? 0.3 : CONF.vignette, 0, 1),
      grain: Math.max(0, CONF.grain === undefined ? 0.06 : CONF.grain),
      mouseInteraction: CONF.mouseInteraction !== false,
      hover: HOVER_EFFECTS[CONF.hoverEffect] !== undefined ? HOVER_EFFECTS[CONF.hoverEffect] : 0,
      mouseStrength: Math.max(0, CONF.mouseStrength === undefined ? 1 : CONF.mouseStrength),
      pulseOnClick: CONF.pulseOnClick !== false,
      intro: CONF.intro !== false,
      lightMode: !!CONF.lightMode,
      paused: !!CONF.paused,
      dpr: CONF.dpr
    };

    var floatTargets = !!gl.getExtension('EXT_color_buffer_float');
    var dots = link(gl, DOT_VERTEX, DOT_FRAGMENT, DOT_UNIFORMS);
    var dust = link(gl, DUST_VERTEX, DOT_FRAGMENT, DUST_UNIFORMS);
    var bright = link(gl, FULLSCREEN, BRIGHT_FRAGMENT, PASS_UNIFORMS);
    var down = link(gl, FULLSCREEN, DOWN_FRAGMENT, PASS_UNIFORMS);
    var up = link(gl, FULLSCREEN, UP_FRAGMENT, PASS_UNIFORMS);
    var composite = link(gl, FULLSCREEN, COMPOSITE_FRAGMENT, COMPOSITE_UNIFORMS);
    if (!dots || !dust || !bright || !down || !up || !composite) return undefined;

    var format = floatTargets ? gl.RGBA16F : gl.RGBA8;
    function makeTarget() { return { texture: null, framebuffer: gl.createFramebuffer(), width: 0, height: 0 }; }
    function allocate(target, width, height) {
      if (target.texture && target.width === width && target.height === height) return;
      if (target.texture) gl.deleteTexture(target.texture);
      var texture = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.texStorage2D(gl.TEXTURE_2D, 1, format, width, height);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.bindFramebuffer(gl.FRAMEBUFFER, target.framebuffer);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0);
      target.texture = texture;
      target.width = width;
      target.height = height;
    }
    var scene = makeTarget();
    var chain = [];
    for (var ci = 0; ci < BLOOM_LEVELS; ci++) chain.push(makeTarget());
    var vao = gl.createVertexArray();

    var probe = document.createElement('canvas');
    probe.width = 1; probe.height = 1;
    var probeContext = probe.getContext('2d', { willReadFrequently: true });
    var reduce = (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) || false;
    var state = {
      time: 0, roll: 0, flow: 0, frame: 0,
      intro: s.intro && !reduce ? 0 : INTRO_SECONDS,
      width: 1, height: 1, fit: 1, colorKey: '',
      glow: [0.26, 0.72, 0.51], line: [0.79, 0.92, 0.86], secondary: [0.21, 0.58, 0.41],
      pointer: { x: 0, y: 0, inside: false },
      hover: { x: 0, y: 0, presence: 0, placed: false },
      look: { x: 0, y: 0, vx: 0, vy: 0 },
      focus: CAMERA + s.focusDepth * 3,
      pulse: { s: 0, age: 9, strength: 0, ribbon: 0 },
      camera: null
    };
    var raf = 0, last = 0, visible = true, alive = true;

    function toRgb(value, fallback) {
      if (!probeContext || !value) return fallback;
      var css = /^[0-9a-f]{3,8}$/i.test(value) ? '#' + value : value;
      probeContext.clearRect(0, 0, 1, 1);
      probeContext.fillStyle = '#000000';
      probeContext.fillStyle = css;
      probeContext.fillRect(0, 0, 1, 1);
      var px = probeContext.getImageData(0, 0, 1, 1).data;
      return [px[0] / 255, px[1] / 255, px[2] / 255];
    }

    function resolveColors() {
      var key = s.glowColor + '|' + s.lineColor + '|' + s.secondaryColor + '|' + s.lightMode;
      if (key === state.colorKey) return;
      state.colorKey = key;
      state.glow = toRgb(s.glowColor, [0.26, 0.72, 0.51]);
      state.secondary = s.secondaryColor ? toRgb(s.secondaryColor, state.glow) : state.glow.map(function (c) { return c * 0.8; });
      if (s.lineColor) state.line = toRgb(s.lineColor, state.glow);
      else state.line = s.lightMode ? state.glow : state.glow.map(function (c) { return c + (1 - c) * 0.72; });
    }

    function centerLocal(ss, t, ribbon, waves) {
      var place = PLACEMENTS[ribbon];
      var ph = place[3];
      var x = ss * RIBBON_LENGTH;
      var y = waves * (0.52 * Math.sin(x * 0.43 + t * 0.31 + ph) + 0.26 * Math.sin(x * 0.79 - t * 0.23 + 1.3 + ph * 0.7)) + place[0] + x * place[2];
      var z = waves * 0.65 * Math.sin(x * 0.33 + t * 0.19 + 0.7 + ph * 1.3) + place[1];
      return [x, y, z];
    }

    function cameraFor() {
      var aspect = state.width / Math.max(state.height, 1);
      var eye = [0, 0, CAMERA];
      var projection = frustum(FOV, aspect, 0.1, 60);
      var view = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -eye[0], -eye[1], -eye[2], 1];
      var orient = orientation(s.perspective * 0.85 + state.look.x * 0.22, 0.12 - state.look.y * 0.14, s.rotation);
      return { eye: eye, viewProj: multiply(projection, view), orient: orient };
    }

    function screenOf(camera, world) {
      var m = camera.viewProj;
      var x = m[0] * world[0] + m[4] * world[1] + m[8] * world[2] + m[12];
      var y = m[1] * world[0] + m[5] * world[1] + m[9] * world[2] + m[13];
      var w = m[3] * world[0] + m[7] * world[1] + m[11] * world[2] + m[15];
      return { x: ((x / w) * 0.5 + 0.5) * state.width, y: (0.5 - (y / w) * 0.5) * state.height, depth: w };
    }

    function nearestOnRibbon(px, py) {
      var camera = state.camera;
      if (!camera) return null;
      var best = null;
      for (var ribbon = 0; ribbon < s.layers; ribbon++) {
        for (var i = 0; i <= 96; i++) {
          var u = i / 96 - 0.5;
          var local = centerLocal(u, state.time, ribbon, s.waves).map(function (c) { return c * s.scale * state.fit; });
          var world = applyMat3(camera.orient, local);
          var screen = screenOf(camera, world);
          var gap = Math.hypot(screen.x - px, screen.y - py);
          if (!best || gap < best.gap) best = { gap: gap, s: u, ribbon: ribbon, depth: screen.depth };
        }
      }
      return best;
    }

    function resize() {
      var width = Math.max(1, container.clientWidth);
      var height = Math.max(1, container.clientHeight);
      var baseDpr = Math.min(s.dpr || window.devicePixelRatio || 1, 2);
      var longest = Math.max(width, height) * baseDpr;
      var ratio = longest > MAX_RENDER_DIM ? (baseDpr * MAX_RENDER_DIM) / longest : baseDpr;
      var pixelWidth = Math.max(1, Math.round(width * ratio));
      var pixelHeight = Math.max(1, Math.round(height * ratio));
      if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
        canvas.width = pixelWidth;
        canvas.height = pixelHeight;
      }
      state.width = width;
      state.height = height;
      state.fit = clampN(width / height / 1.5, 0.6, 1);
      render();
    }

    function drawPass(program, target, source, texel) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, target.framebuffer);
      gl.viewport(0, 0, target.width, target.height);
      gl.useProgram(program.program);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, source.texture);
      gl.uniform1i(program.uniforms.uSource, 0);
      gl.uniform2f(program.uniforms.uTexel, texel[0], texel[1]);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    }

    function render() {
      resolveColors();
      var camera = cameraFor();
      state.camera = camera;
      var ratio = canvas.height / Math.max(state.height, 1);
      var intro = s.paused || reduce ? 1 : clampN(state.intro / INTRO_SECONDS, 0, 1);
      var introEase = 1 - (1 - intro) * (1 - intro) * (1 - intro);

      allocate(scene, canvas.width, canvas.height);
      gl.bindVertexArray(vao);
      gl.bindFramebuffer(gl.FRAMEBUFFER, scene.framebuffer);
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE);

      var dotsPerFiber = Math.round(260 * s.density);
      var blurCap = 22 * clampN(Math.sqrt(56000 / (s.threads * dotsPerFiber * s.layers)), 0.45, 1);
      var area = Math.pow(Math.max(0.8 * s.thickness, 0.45), 2) / 0.64;
      var load = Math.pow((s.threads / 72) * s.density * area, -0.75);
      gl.useProgram(dots.program);
      var u = dots.uniforms;
      gl.uniform1f(u.uTime, state.time);
      gl.uniform1f(u.uTwist, s.twist);
      gl.uniform1f(u.uRoll, state.roll);
      gl.uniform1f(u.uWaves, s.waves);
      gl.uniform1f(u.uWidth, 0.62 * s.spread);
      gl.uniformMatrix3fv(u.uOrient, false, camera.orient);
      gl.uniform1f(u.uScale, s.scale * state.fit);
      gl.uniformMatrix4fv(u.uViewProj, false, camera.viewProj);
      gl.uniform3f(u.uEye, camera.eye[0], camera.eye[1], camera.eye[2]);
      gl.uniform2f(u.uViewport, canvas.width, canvas.height);
      gl.uniform1f(u.uDpr, ratio);
      gl.uniform1f(u.uFibers, s.threads);
      gl.uniform1f(u.uDots, dotsPerFiber);
      gl.uniform1f(u.uFlow, state.flow);
      gl.uniform1f(u.uSize, 1.6 * s.thickness);
      gl.uniform1f(u.uFocus, state.focus);
      gl.uniform1f(u.uDof, s.depthOfField);
      gl.uniform1f(u.uMaxCoc, blurCap);
      gl.uniform1f(u.uFocal, CAMERA);
      gl.uniform1f(u.uIntro, introEase);
      gl.uniform4f(u.uPulse, state.pulse.s, state.pulse.age, state.pulse.strength, state.pulse.ribbon);
      gl.uniform4f(u.uHover, state.hover.x * ratio, (state.height - state.hover.y) * ratio, 140 * ratio, state.hover.presence * s.mouseStrength);
      gl.uniform1f(u.uPart, s.hover === 1 ? 1 : 0);
      gl.uniform1f(u.uDotLength, s.dotLength);
      gl.uniform1f(u.uSparkle, s.sparkle);
      gl.uniform1f(u.uDepthSpread, 0.12);
      gl.uniform1f(u.uVolume, s.volume);
      gl.uniform3f(u.uGlowColor, state.glow[0], state.glow[1], state.glow[2]);
      gl.uniform3f(u.uLineColor, state.line[0], state.line[1], state.line[2]);
      gl.uniform3f(u.uSecondaryColor, state.secondary[0], state.secondary[1], state.secondary[2]);
      gl.uniform1f(u.uTips, s.tips);
      gl.uniform1f(u.uGradient, s.gradient);
      gl.uniform1f(u.uFold, s.foldGlow);
      for (var ribbon = 0; ribbon < s.layers; ribbon++) {
        var place = PLACEMENTS[ribbon];
        gl.uniform1f(u.uRibbon, ribbon);
        gl.uniform4f(u.uPlace, place[0], place[1], place[2], place[3]);
        gl.uniform1f(u.uGain, RIBBON_GAIN[ribbon] * load);
        gl.uniform1f(u.uTint, RIBBON_TINT[ribbon]);
        gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, s.threads * dotsPerFiber);
      }

      var dustCount = Math.round(420 * s.particles);
      if (dustCount > 0) {
        gl.useProgram(dust.program);
        var d = dust.uniforms;
        gl.uniformMatrix4fv(d.uViewProj, false, camera.viewProj);
        gl.uniform2f(d.uViewport, canvas.width, canvas.height);
        gl.uniform1f(d.uDpr, ratio);
        gl.uniform1f(d.uTime, state.time);
        gl.uniform1f(d.uSize, 2.2 * s.thickness);
        gl.uniform1f(d.uFocus, state.focus);
        gl.uniform1f(d.uDof, s.depthOfField);
        gl.uniform1f(d.uMaxCoc, 22);
        gl.uniform1f(d.uFocal, CAMERA);
        gl.uniform1f(d.uIntro, introEase);
        gl.uniform1f(d.uSparkle, s.sparkle);
        gl.uniform1f(d.uScale, s.scale * state.fit);
        gl.uniform1f(d.uGradient, s.gradient);
        gl.uniform1f(d.uGain, 1 / s.thickness);
        gl.uniform3f(d.uGlowColor, state.glow[0], state.glow[1], state.glow[2]);
        gl.uniform3f(d.uLineColor, state.line[0], state.line[1], state.line[2]);
        gl.uniform3f(d.uSecondaryColor, state.secondary[0], state.secondary[1], state.secondary[2]);
        gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, dustCount);
      }
      gl.disable(gl.BLEND);

      var blooming = s.glow > 0.001 && !s.lightMode;
      gl.bindVertexArray(vao);
      if (blooming) {
        chain.forEach(function (target, index) {
          allocate(target, Math.max(1, Math.round(canvas.width / Math.pow(2, index + 1))), Math.max(1, Math.round(canvas.height / Math.pow(2, index + 1))));
        });
        drawPass(bright, chain[0], scene, [0.5 / scene.width, 0.5 / scene.height]);
        for (var bi = 1; bi < BLOOM_LEVELS; bi++) drawPass(down, chain[bi], chain[bi - 1], [1 / chain[bi - 1].width, 1 / chain[bi - 1].height]);
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.ONE, gl.ONE);
        for (var bj = BLOOM_LEVELS - 1; bj > 0; bj--) drawPass(up, chain[bj - 1], chain[bj], [0.5 / chain[bj].width, 0.5 / chain[bj].height]);
        gl.disable(gl.BLEND);
      }

      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.useProgram(composite.program);
      var c = composite.uniforms;
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, scene.texture);
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, blooming ? chain[0].texture : scene.texture);
      gl.uniform1i(c.uScene, 0);
      gl.uniform1i(c.uBloom, 1);
      gl.uniform1f(c.uGlow, blooming ? s.glow : 0);
      gl.uniform1f(c.uBrightness, s.brightness);
      gl.uniform1f(c.uLightMode, s.lightMode ? 1 : 0);
      gl.uniform1f(c.uGrain, s.grain);
      gl.uniform1f(c.uVignette, s.vignette);
      gl.uniform1f(c.uFrame, state.frame % 977);
      gl.uniform2f(c.uView, canvas.width, canvas.height);
      gl.uniform1f(c.uDpr, ratio);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, null);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, null);
      gl.bindVertexArray(null);
    }

    function frame(now) {
      raf = 0;
      if (!alive || !visible || document.hidden) return;
      var elapsed = last ? (now - last) / 1000 : 1 / 60;
      var dt = Math.min(0.05, elapsed);
      last = now;
      var moving = !s.paused && !reduce;
      if (moving) {
        state.frame += 1;
        state.time += dt * s.speed;
        state.roll += dt * s.speed * s.rollSpeed;
        state.flow += dt * s.flow * 12;
        state.intro += Math.min(elapsed, 1);
      } else if (state.intro < INTRO_SECONDS) {
        state.intro = INTRO_SECONDS;
      }
      state.pulse.age += dt;
      state.pulse.strength = Math.pow(Math.max(0, 1 - state.pulse.age / 1.8), 2);

      var pointer = state.pointer, hover = state.hover, look = state.look;
      var active = s.mouseInteraction && pointer.inside && !reduce;
      if (active && !hover.placed) { hover.x = pointer.x; hover.y = pointer.y; hover.placed = true; }
      hover.x += (pointer.x - hover.x) * (1 - Math.exp(-dt / 0.08));
      hover.y += (pointer.y - hover.y) * (1 - Math.exp(-dt / 0.08));
      var goal = active ? 1 : 0;
      hover.presence += (goal - hover.presence) * (1 - Math.exp(-dt / (goal > hover.presence ? 0.3 : 0.6)));
      if (!active && hover.presence < 0.001) hover.placed = false;
      var lookX = active ? (pointer.x / state.width - 0.5) * 0.5 : 0;
      var lookY = active ? (0.5 - pointer.y / state.height) * 0.5 : 0;
      look.vx += (30 * (lookX - look.x) - 11 * look.vx) * dt;
      look.vy += (30 * (lookY - look.y) - 11 * look.vy) * dt;
      look.x += look.vx * dt;
      look.y += look.vy * dt;

      var resting = CAMERA + s.focusDepth * 3;
      var focusGoal = resting;
      if (active && s.hover === 0) {
        var near = nearestOnRibbon(hover.x, hover.y);
        if (near) focusGoal = resting + (near.depth - resting) * hover.presence * Math.min(1, s.mouseStrength);
      }
      state.focus += (focusGoal - state.focus) * (1 - Math.exp(-dt / 0.35));

      render();
      var settling =
        Math.abs(goal - hover.presence) > 0.002 ||
        Math.abs(lookX - look.x) > 0.0002 ||
        Math.abs(lookY - look.y) > 0.0002 ||
        Math.abs(focusGoal - state.focus) > 0.001 ||
        state.pulse.strength > 0.001;
      if (moving || settling) raf = requestAnimationFrame(frame);
      else last = 0;
    }

    function wake() {
      if (!raf && alive && visible && !document.hidden) raf = requestAnimationFrame(frame);
    }

    function onPointerMove(event) {
      var rect = container.getBoundingClientRect();
      var x = event.clientX - rect.left;
      var y = event.clientY - rect.top;
      state.pointer.x = x;
      state.pointer.y = y;
      state.pointer.inside = x >= 0 && y >= 0 && x <= rect.width && y <= rect.height;
      wake();
    }

    function onPointerDown(event) {
      if (!s.mouseInteraction || !s.pulseOnClick || event.button !== 0 || reduce) return;
      if (event.target instanceof Element && event.target.closest('a, button, input, textarea, select, label, [role="button"]')) return;
      var rect = container.getBoundingClientRect();
      var x = event.clientX - rect.left;
      var y = event.clientY - rect.top;
      if (x < 0 || y < 0 || x > rect.width || y > rect.height) return;
      var near = nearestOnRibbon(x, y);
      if (near) state.pulse = { s: near.s, age: 0, strength: 1, ribbon: near.ribbon };
      wake();
    }

    function onPointerLeave() { state.pointer.inside = false; wake(); }
    function onVisibility() { last = 0; wake(); }

    var resizeObserver = new ResizeObserver(resize);
    resizeObserver.observe(container);
    var intersection = new IntersectionObserver(function (entries) {
      visible = entries.some(function (entry) { return entry.isIntersecting; });
      if (visible) { last = 0; wake(); }
    });
    intersection.observe(container);
    window.addEventListener('pointermove', onPointerMove, { passive: true });
    window.addEventListener('pointerdown', onPointerDown);
    document.documentElement.addEventListener('pointerleave', onPointerLeave);
    document.addEventListener('visibilitychange', onVisibility);
    resize();
    wake();

    /* 调试把手：时间是否在走、手动重渲、直读像素 */
    container.__gf = { state: state, render: render, gl: gl, canvas: canvas };

    return function () {
      alive = false;
      cancelAnimationFrame(raf);
      resizeObserver.disconnect();
      intersection.disconnect();
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerdown', onPointerDown);
      document.documentElement.removeEventListener('pointerleave', onPointerLeave);
      document.removeEventListener('visibilitychange', onVisibility);
      gl.deleteVertexArray(vao);
      [scene].concat(chain).forEach(function (target) {
        if (target.texture) gl.deleteTexture(target.texture);
        gl.deleteFramebuffer(target.framebuffer);
      });
      [dots, dust, bright, down, up, composite].forEach(function (entry) { gl.deleteProgram(entry.program); });
    };
  }

  /* ── 挂载：全页固定背景，垫在纸底上、内容下 ──────────────────── */
  function mount() {
    if (document.getElementById('gf-bg')) return;
    var host = document.createElement('div');
    host.id = 'gf-bg';
    var canvas = document.createElement('canvas');
    canvas.setAttribute('aria-hidden', 'true');
    host.appendChild(canvas);
    document.body.insertBefore(host, document.body.firstChild);
    var teardown = setup(host, canvas, CONFIG);
    if (!teardown) host.remove();   // WebGL2 不可用就整块撤掉，页面照常
  }

  window.GhostFibers = { mount: mount, CONFIG: CONFIG };
  if (document.readyState !== 'loading') mount();
  else document.addEventListener('DOMContentLoaded', mount);
})();
