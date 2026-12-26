// MAYANK renderer: WebGL2, no dependencies. One draw for the dim structure (additive), one for the
// entities (depth-tested discs), one for relations (lines), one for the instrument floor.
// Positions morph on the GPU: every particle has a `from` and a `to` and its own delay, so a change
// of form flows instead of cutting. CPU code mirrors the easing exactly (morphAt) for picking.
// The human form is an organism, not a scan: it breathes through anatomical weights per particle (chest,
// abdomen, shoulders, neck, head, hands) driven by a CPU oscillator (Embody), never by a global scale.

const VS_POINTS = `#version 300 es
precision highp float;
layout(location=0) in vec3 aFrom;
layout(location=1) in vec3 aTo;
layout(location=2) in float aSeed;
layout(location=3) in float aSize;
layout(location=4) in vec3 aColor;
layout(location=5) in float aRef;      // entity index this particle shows or belongs to; -1 none
layout(location=6) in vec3 aNormal;    // outward surface normal of the body at this point
layout(location=7) in vec4 aInfo;      // layer id, fibre distance (or brain depth), head weight, hand weight
layout(location=8) in vec4 aAnat;      // chest, abdomen, shoulders, neck weights
layout(location=9) in vec4 aLookFA;    // structure's look in the form it leaves: colour, opacity
layout(location=10) in vec4 aLookFB;   //   size, flow speed, flow phase, mode (1 height shaded, 2 breathing)
layout(location=11) in vec4 aLookTA;   // and in the form it enters
layout(location=12) in vec4 aLookTB;
layout(location=13) in float aRefT;    // the record it belongs to in the form it enters
uniform mat4 uProj, uView;
uniform float uTime, uMix, uScale, uEntities, uLight, uFlow, uSubFollow, uSubLight;
uniform float uBody, uBA, uAwake, uReduced, uFocus, uXfade;   // body-form weight, breath amplitude, awakening, reduced motion, camera distance
uniform vec3 uEye, uTint;
uniform vec4 uB0;      // breath: curve (0 exhaled .. 1 full), velocity, abdomen curve (lagged), glow (settles slowly)
uniform vec4 uB1;      // breath wave front along the nervous tree
uniform vec4 uSec;     // secondary motion: head yaw, head pitch, weight shift, finger curl
uniform vec4 uAttn;    // attention: head yaw, pitch, upper-body yaw
uniform vec4 uCog;     // cognitive state: neural, brain, disagreement, stillness
uniform vec2 uUnc;     // selected record index, its uncertainty (0 sure .. 1 a coin flip)
uniform vec4 uWaves[6];// real events in flight: start time, strength, kind (0 speech from the head, 1 fibre pulse from the spine)
uniform sampler2D uState;              // per entity: r activation, g flags, b search, a visibility
uniform int uIsEntity;
out vec3 vColor; out float vAlpha; out float vRing; out float vCore; out float vK; out float vBright; out float vFuzz;

const vec3 PLAT = vec3(0.98, 0.90, 0.80), CYAN = vec3(0.30, 0.74, 0.86), VIOLET = vec3(0.52, 0.42, 0.80), AMBER = vec3(0.93, 0.67, 0.30);

float stagger(float m, float s) { float t = clamp(m * 1.7 - s * 0.7, 0.0, 1.0); return t * t * (3.0 - 2.0 * t); }
vec3 curl(vec3 p, float t) {
  return vec3(sin(p.y * 7.1 + t * 0.9) + sin(p.z * 5.3 - t * 0.6),
              sin(p.z * 6.7 + t * 0.7) + sin(p.x * 4.9 + t * 1.1),
              sin(p.x * 6.1 - t * 0.8) + sin(p.y * 5.7 + t * 0.5)) * 0.5;
}
// records and structure travel on gentle arcs, bowed sideways and lifted a little, and settle where they belong
vec3 arcOff(vec3 d, float seed, float mid) {
  float L = length(d), al = length(d.xz);
  vec3 ax = al > 1e-4 ? vec3(-d.z, 0.0, d.x) / al : vec3(1.0, 0.0, 0.0);
  float sg = fract(seed * 37.0) > 0.5 ? 1.0 : -1.0;
  return (ax * sg * 0.19 + vec3(0.0, 0.09, 0.0)) * L * mid;
}
vec3 rotY(vec3 v, float a) { float c = cos(a), s = sin(a); return vec3(c * v.x + s * v.z, v.y, -s * v.x + c * v.z); }
vec3 rotX(vec3 v, float a) { float c = cos(a), s = sin(a); return vec3(v.x, c * v.y - s * v.z, s * v.y + c * v.z); }
float band(float y, float a, float b, float s) { return smoothstep(a - s, a + s, y) * (1.0 - smoothstep(b - s, b + s, y)); }
// the same weights as anatomy() in mayank-forms.js, for records, which carry none
vec4 anatPos(vec3 p) {
  float ax = abs(p.x);
  return vec4(band(p.y, 0.29, 0.52, 0.05) * (1.0 - smoothstep(0.16, 0.22, ax)),
              band(p.y, 0.10, 0.28, 0.05) * (1.0 - smoothstep(0.15, 0.20, ax)) * (0.45 + 0.55 * smoothstep(-0.03, 0.06, p.z)),
              exp(-pow(length(vec2(ax - 0.19, p.y - 0.54)) / 0.11, 2.0)),
              band(p.y, 0.60, 0.70, 0.03) * (1.0 - smoothstep(0.05, 0.09, ax)));
}
void main() {
  bool snap = uReduced > 0.5 && uXfade > 0.5;                                   // reduced motion: a quick crossfade, nothing travels
  float m = snap ? step(0.5, uMix) : stagger(uMix, aSeed);
  vec3 p = mix(aFrom, aTo, m);
  float mid = snap ? 0.0 : sin(m * 3.14159);
  if (uReduced < 0.5) p += arcOff(aTo - aFrom, aSeed, mid);
  p += curl(p * 1.3 + aSeed * 9.0, uTime) * ((0.11 * mid + 0.0035) * (1.0 - 0.9 * uReduced));   // flow in transit, drift at rest
  bool ent = uIsEntity == 1;
  vec4 lA = mix(aLookFA, aLookTA, m), lB = mix(aLookFB, aLookTB, m);
  float lMode = m > 0.5 ? aLookTB.w : aLookFB.w;
  float refIdx = ent ? aRef : (m > 0.5 ? aRefT : aRef);
  vec3 n = aNormal; vec4 an = aAnat; float lay = aInfo.x, headW = aInfo.z, handW = aInfo.w, fd = aInfo.y;
  if (ent) { an = anatPos(p); headW = smoothstep(0.64, 0.72, p.y) * (1.0 - smoothstep(0.12, 0.2, abs(p.x))); handW = 0.0; lay = 5.0; }

  vec4 st = vec4(0.0, 0.0, 0.0, 1.0);
  if (refIdx >= 0.0) {
    float w = 2048.0;
    st = texelFetch(uState, ivec2(int(mod(refIdx, w)), int(floor(refIdx / w))), 0);
  }
  float act = st.r, flags = st.g * 255.0, search = st.b, vis = st.a;

  // ---- respiration and secondary motion: only on the human body, only through anatomical weights
  float hb = uBody * uBA;
  float b = uB0.x, bl = uB0.z, glow = uB0.w;
  if (uBody > 0.001) {
    vec3 d = vec3(0.0);
    d.x += p.x * 0.135 * an.x * b;                                   // rib cage widens, chest-weighted
    d.z += ((p.z + 0.02) * 0.150 + 0.012) * an.x * b;                // and deepens, with a slight lift
    d.y += 0.030 * an.x * b + 0.040 * an.z * b + 0.014 * an.w * b;   // lift: chest, shoulders rise, neck follows
    d.z += 0.055 * an.y * bl; d.x += p.x * 0.06 * an.y * bl;        // the abdomen moves forward, a beat later
    if (lay > 2.5 && lay < 3.5) d -= n * 0.075 * b;                  // the atmosphere draws inward
    p += d * hb;
    float lowW = smoothstep(-0.85, 0.15, p.y);                       // a slow weight shift, planted at the feet
    p.x += uSec.z * 0.020 * lowW * uBody;
    float up = smoothstep(0.0, 0.5, p.y);                            // attention turns the upper body a little
    p = vec3(0.006, 0.12, 0.0) + rotY(p - vec3(0.006, 0.12, 0.0), uAttn.z * up * uBody);
    vec3 pv = vec3(0.006, 0.655 + 0.016 * b * hb, 0.0);               // the head turns about the base of the neck
    float hw = headW * uBody;
    p = pv + rotX(rotY(p - pv, (uSec.x + uAttn.x) * hw), (uSec.y + uAttn.y) * hw);
    float hh = handW * handW * uSec.w * uBody;                       // a tiny finger curl, toward the thigh
    p.x -= sign(p.x) * 0.010 * hh; p.z += 0.004 * hh;
  }
  // an uncertain belief is held diffusely: its own structure loosens in proportion to how near 50% it is
  bool unc = refIdx >= 0.0 && abs(refIdx - uUnc.x) < 0.5 && uUnc.y > 0.0;
  if (unc && !ent) p += curl(p * 2.3 + aSeed * 5.0, uTime * 1.4) * 0.045 * uUnc.y;

  vec4 mv = uView * vec4(p, 1.0);
  gl_Position = uProj * mv;
  bool selected = mod(flags, 2.0) >= 1.0, hovered = mod(floor(flags / 2.0), 2.0) >= 1.0;
  bool trail = mod(floor(flags / 4.0), 2.0) >= 1.0, pending = mod(floor(flags / 8.0), 2.0) >= 1.0;
  bool conflict = mod(floor(flags / 16.0), 2.0) >= 1.0, contested = mod(floor(flags / 32.0), 2.0) >= 1.0;
  if (!ent) vis = mix(1.0, vis, uSubFollow) * uSubLight;   // structure of a form shows whatever it belongs to (a gathering dims it)
  float boost = 1.0 + act * 1.6 + search * 1.2 + (hovered ? 0.8 : 0.0) + (selected ? 1.4 : 0.0) + (trail ? 0.5 : 0.0);
  float size = aSize * uScale * boost / max(0.25, -mv.z);
  if (!ent) size *= mix(0.55, 1.0, vis) * lB.x;
  vec3 c = (ent ? aColor : lA.rgb) * (uLight * (0.7 + 0.3 * vis));
  // structure's own motion and light: packets travelling along a filament, a height-shaded landscape, a contradiction that breathes
  float pk = 0.0;
  if (!ent && lB.y > 0.001) pk = uReduced > 0.5 ? 0.12 : pow(0.5 + 0.5 * sin(6.2832 * (lB.z - uTime * lB.y)), 6.0);
  if (!ent && lMode > 0.5 && lMode < 1.5) {
    float hh = smoothstep(-0.78, 0.45, p.y);
    c = mix(vec3(0.42, 0.26, 0.24), vec3(1.0, 0.86, 0.70), hh) * (0.55 + 0.45 * hh) * uLight;
    float ct = 1.0 - smoothstep(0.0, 0.10, abs(sin((p.y + 0.55) * 11.424)));   // a contour at every quarter of probability
    c *= 1.0 + 0.9 * ct; pk += 0.25 * ct;
  }
  if (!ent && lMode > 1.5) c = mix(c, AMBER, 0.3 + (uReduced > 0.5 ? 0.0 : 0.2 * sin(uTime * 2.4 + aSeed * 30.0)));
  c *= 1.0 + 1.1 * pk;
  c = mix(c, vec3(1.0, 0.93, 0.84), clamp((act * 0.75 + search * 0.55) * (ent ? 1.0 : 0.6), 0.0, 1.0));
  if (pending) c = mix(c, vec3(0.50, 0.82, 0.86), 0.55 + 0.25 * sin(uTime * 4.0));
  if (conflict || contested) c = mix(c, AMBER, 0.5 + 0.3 * sin(uTime * 3.0));   // a contradiction does not rest, and it is amber
  float flowPulse = 0.65 + 0.35 * sin(uTime * 2.6 - aSeed * 40.0);
  float base = ent ? 1.0 : mix(1.0, flowPulse, uFlow);
  float alpha = base * mix(0.04, 1.0, vis) * (ent ? 1.0 : (0.62 + act * 0.32 + search * 0.3) * lA.a);   // a lit region glows, it does not bloom
  if (!ent) size *= 1.0 + 0.5 * pk;
  float k = 3.2, bright = 0.0;

  if (!ent && uBody > 0.001) {
    // ---- the body's own light: layer by layer. Copper is the main read; cyan and violet are accents.
    vec3 ed = normalize(uEye - p);
    float ndv = dot(n, ed);
    float rim = pow(1.0 - clamp(abs(ndv), 0.0, 1.0), 2.0);            // brighter where the surface turns from the eye
    float facing = smoothstep(-0.4, 0.45, ndv);
    float att = 1.0 - 0.30 * clamp((-mv.z - uFocus) / 0.35, -1.0, 1.0);   // the near side reads brighter than the far
    float wave = 0.0, waveN = 0.0;
    for (int i = 0; i < 6; i++) {
      vec4 w = uWaves[i];
      float age = uTime - w.x;
      if (w.y <= 0.0 || age < 0.0 || age > 2.0) continue;
      float fade = (1.0 - age / 2.0) * w.y;
      if (w.z < 0.5) {
        if (uReduced > 0.5) wave += fade * (headW * 0.9 + an.x * 0.5);                     // no travel: a static glow
        else wave += fade * exp(-pow((p.y - (0.95 - age * 0.78)) / 0.075, 2.0)) * step(-0.2, p.y);
      } else {
        if (uReduced > 0.5) waveN += fade * 0.5;
        else waveN += fade * exp(-pow((fd - age * 0.75) / 0.11, 2.0));
      }
    }
    vec3 cB; float aB, sB;
    if (lay < 0.5) {                                                   // membrane
      vec3 cu = uTint * (0.85 + 0.3 * fract(aSeed * 13.0));   // one continuous tint over the whole body; only records carry a kind's colour
      cB = mix(cu, PLAT, clamp(rim * 0.40 + 0.02, 0.0, 0.45));
      cB *= (0.46 + 1.1 * rim + 0.12 * facing) * att * uLight;   // a luminous outline and depth, dimmer inside, so records read first
      cB *= 1.0 + 1.1 * glow * hb * (an.x + 0.4 * an.y) + 0.12 * b * hb * an.z;              // light rises in the chest, settles slowly
      cB += PLAT * wave * 0.9;
      aB = 0.62; sB = 0.78 + 0.3 * rim; k = 4.0;
    } else if (lay < 1.5) {                                            // neural: a restrained cyan
      float shimmer = 0.5 + 0.5 * sin(uTime * 1.1 + aSeed * 37.0);      // a calm, uniform baseline, not a claim
      float bw = uReduced > 0.5 ? 0.45 * b : exp(-pow((fd - uB1.x) / 0.13, 2.0));   // the breath's soft wave up the tree
      float live = uCog.x * (0.35 + 1.4 * act);                         // only where real records are involved
      cB = CYAN * (0.52 + 0.16 * shimmer + 0.55 * bw * hb + live + waveN * 1.1) * att * uLight;
      cB = mix(cB, AMBER * length(cB) * 0.9, uCog.z * 0.25);
      cB += PLAT * wave * 0.6;
      aB = 0.55 + 0.4 * (bw * hb + live + waveN); sB = 0.9; k = 4.5;
      bright = clamp(live + waveN * 0.8, 0.0, 1.0);
    } else if (lay < 2.5) {                                            // sparse volumetric field
      cB = uTint * 0.55 * att * uLight; aB = 0.34; sB = 0.9; k = 3.5;
    } else if (lay < 3.5) {                                            // faint violet atmosphere
      float tw = 0.7 + 0.3 * sin(uTime * 0.7 + aSeed * 50.0);
      cB = VIOLET * 0.34 * tw * att * (0.8 + 0.5 * b * hb) * uLight; aB = 0.45; sB = 1.7; k = 2.6;
    } else {                                                           // brain: cortex shells to a bright core
      float core = aInfo.y;
      float think = uCog.y * max(0.0, sin(uTime * 2.4 + aSeed * 60.0)) * step(0.62, fract(aSeed * 7.0));
      cB = mix(vec3(0.95, 0.66, 0.40), PLAT, 0.25 + 0.5 * core) * (0.62 + 0.42 * core) * att * uLight;
      cB *= 1.0 + 0.9 * glow * hb * core + 1.6 * think;
      cB += PLAT * wave * 0.8;
      aB = 0.8; sB = 1.0; k = 3.6; bright = clamp(think * 0.8 + 0.4 * glow * hb * core, 0.0, 1.0);
    }
    if (lay < 0.5 || lay > 1.5) {
      cB = mix(cB, vec3(1.0, 0.93, 0.84), clamp((act * 0.75 + search * 0.55) * 0.6, 0.0, 1.0));
      aB *= 0.8 + act * 0.4 + search * 0.4;
    }
    bright = max(bright, clamp(wave, 0.0, 1.0));
    c = mix(c, cB, uBody); alpha = mix(alpha, aB * mix(0.04, 1.0, vis) , uBody); size = mix(size, size * sB, uBody); k = mix(3.2, k, uBody);
  }
  if (unc) { alpha *= 1.0 - 0.3 * uUnc.y; size *= 1.0 + 0.7 * uUnc.y; }
  if (ent) {
    size *= 2.5; c = mix(c * 1.25 + vec3(0.17, 0.12, 0.085), vec3(1.0, 0.93, 0.84), 0.3);       // records: the largest, brightest points, the sprite carrying a halo
    if (unc) size *= 1.0 + 0.6 * uUnc.y;
  }
  size *= 1.0 + 1.1 * bright;
  if (!ent) size = min(size, 7.0);                      // close up, structure stays fine grained
  if (ent) size = min(size, 1.9 * uScale);                  // a record stays a distinct point at close range, never a glob
  if (ent) size *= 1.0 - 0.4 * headW * uBody;               // the head holds the most records in the least room: smaller there, in the body only
  if (ent) size = mix(min(size, 5.0), size, smoothstep(0.05, 0.4, vis));   // a distant record out of focus never swells as the camera nears it
  gl_PointSize = clamp(size, ent ? mix(3.0, 8.0, smoothstep(0.05, 0.4, vis)) : 1.0, 64.0);   // a record is never smaller than a readable dot (a distant one, out of focus, may be)
  float fx = uXfade > 0.5 ? clamp(abs(2.0 * uMix - 1.0) * 1.15, 0.0, 1.0) : 1.0;   // reduced motion: out, then in
  if (!ent) c *= 1.0 + 0.4 * (1.0 - uBody);       // structure outside the body is exposed as the body is
  vColor = c; vAlpha = alpha * uAwake * fx; vRing = selected ? 1.0 : (hovered ? 0.6 : 0.0); vCore = ent ? 1.0 : 0.0;
  vK = k; vBright = bright; vFuzz = unc ? uUnc.y : 0.0;
}`;

const FS_POINTS = `#version 300 es
precision highp float;
in vec3 vColor; in float vAlpha; in float vRing; in float vCore; in float vK; in float vBright; in float vFuzz;
out vec4 o;
void main() {
  vec2 q = gl_PointCoord * 2.0 - 1.0;
  float r = length(q);
  if (r > 1.0) discard;
  if (vCore > 0.5) {
    float rr = r / 0.64;                                              // the disc, inside a soft halo
    float disc = rr < 1.0 ? smoothstep(1.0, 0.82, rr) * (0.55 + 0.45 * smoothstep(0.9, 0.0, rr)) : 0.0;
    disc *= 1.0 - 0.5 * vFuzz * smoothstep(0.2, 1.0, rr);
    float ring = vRing > 0.0 ? smoothstep(0.08, 0.0, abs(rr - 0.86)) * vRing : 0.0;
    float hole = vRing > 0.9 ? smoothstep(0.52, 0.62, rr) : 1.0;     // a selected entry is a ring, as in a record you hold
    float halo = (0.19 + 0.25 * vFuzz) * exp(-r * r * 5.0) * (1.0 - smoothstep(0.7, 1.0, r));
    o = vec4(vColor * (disc * hole + ring * 1.4 + halo * vAlpha), max(max(disc * hole, ring), halo * 0.5) * vAlpha);
  } else {
    float glow = exp(-r * r * vK) + vBright * 0.45 * (1.0 - r) * (1.0 - r);
    o = vec4(vColor * glow * vAlpha, glow * vAlpha);
  }
}`;

const VS_LINES = `#version 300 es
precision highp float;
layout(location=0) in vec3 aFrom;
layout(location=1) in vec3 aTo;
layout(location=2) in vec4 aColor;
layout(location=3) in float aAF;       // opacity in the form it leaves (a relation not drawn there starts at 0)
uniform mat4 uProj, uView; uniform float uMix, uAwake, uXfade, uReduced;
out vec4 vColor;
void main() {
  bool snap = uReduced > 0.5 && uXfade > 0.5;
  float t = snap ? step(0.5, uMix) : clamp(uMix * 1.7 - 0.35, 0.0, 1.0); t = t * t * (3.0 - 2.0 * t);
  gl_Position = uProj * uView * vec4(mix(aFrom, aTo, t), 1.0);
  // relations dim while the records travel, and the new ones come up as they land
  float ta = smoothstep(0.35, 0.85, uMix), env = 1.0 - 0.8 * sin(3.14159 * clamp(uMix, 0.0, 1.0));
  float a = snap ? (uMix < 0.5 ? aAF : aColor.a) * clamp(abs(2.0 * uMix - 1.0) * 1.15, 0.0, 1.0) : mix(aAF, aColor.a, ta) * env;
  vColor = vec4(aColor.rgb, a * uAwake);
}`;
const FS_LINES = `#version 300 es
precision highp float; in vec4 vColor; out vec4 o; void main() { o = vec4(vColor.rgb * vColor.a, vColor.a); }`;

const VS_BG = `#version 300 es
layout(location=0) in vec2 aPos; out vec2 vUv;
void main() { vUv = aPos * 0.5 + 0.5; gl_Position = vec4(aPos, 0.999, 1.0); }`;
// deep obsidian with depth: a warm bloom behind the figure, a faint violet haze high up, a floor glow under the feet
const FS_BG = `#version 300 es
precision highp float; in vec2 vUv; uniform float uTime; uniform vec2 uRes; uniform float uAwake; out vec4 o;
float h(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5453); }
void main() {
  vec2 p = (vUv - vec2(0.5, 0.54)) * vec2(uRes.x / uRes.y, 1.0);
  float d = length(p);
  vec3 c = vec3(0.016, 0.013, 0.013) + vec3(0.085, 0.052, 0.034) * exp(-d * d * 3.2) * (0.35 + 0.65 * uAwake);
  c += vec3(0.020, 0.016, 0.034) * exp(-pow((vUv.y - 0.78) / 0.30, 2.0)) * exp(-p.x * p.x * 5.0);
  c += vec3(0.060, 0.033, 0.020) * exp(-(pow(p.x / 0.42, 2.0) + pow((vUv.y - 0.115) / 0.035, 2.0)));
  c *= 1.0 - 0.38 * smoothstep(0.55, 1.15, d);
  c += (h(gl_FragCoord.xy + fract(uTime)) - 0.5) * 0.012;             // film grain, against banding
  o = vec4(c, 1.0);
}`;

// simulated hands: joints as soft discs (bones use the line program)
const VS_HAND = `#version 300 es
layout(location=0) in vec3 aPos; layout(location=1) in vec4 aColor;
uniform mat4 uProj, uView; uniform float uSize; out vec4 vColor;
void main() { vec4 mv = uView * vec4(aPos, 1.0); gl_Position = uProj * mv; gl_PointSize = clamp(uSize / max(0.05, -mv.z), 2.0, 40.0); vColor = aColor; }`;
const FS_HAND = `#version 300 es
precision highp float; in vec4 vColor; out vec4 o;
uniform float uRing;   // 1: a ring (where a peak stood before a change), else a soft disc
void main() { float r = length(gl_PointCoord * 2.0 - 1.0); if (r > 1.0) discard;
  float a = (uRing > 0.5 ? smoothstep(0.5, 0.72, r) * smoothstep(1.0, 0.86, r) : smoothstep(1.0, 0.55, r)) * vColor.a; o = vec4(vColor.rgb * a, a); }`;
// a headset lens: the scene seen through a soft-edged circle per eye
const FS_LENS = `#version 300 es
precision highp float; in vec2 vUv; uniform vec2 uRes; out vec4 o;
void main() { vec2 p = (vUv - 0.5) * vec2(uRes.x / uRes.y, 1.0); float d = length(p * vec2(0.92, 1.0));
  float a = smoothstep(0.43, 0.56, d); o = vec4(0.0, 0.0, 0.0, a); }`;


// ---------------------------------------------------------------- embodiment: breath, secondary motion, state
// Pure functions of their inputs, so they are tested in node (tests/test_mayank_embody.py).
const ss = (a, b, x) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

// What the body is doing, from what is really happening. Each flag below is set by the page from a real
// signal (see docs/MAYANK.md); with none of them set the state is idle. These are visual metaphors for
// computational states, not claims about feeling.
export function cognitiveState(sig = {}) {
  const s = {
    listening: !!sig.listening, speaking: !!sig.speaking, reasoning: !!sig.reasoning, executing: Math.max(0, Math.min(1, +sig.executing || 0)),
    debating: !!sig.debating, learning: !!sig.learning, selected: !!sig.selected,
    uncertainty: sig.uncertainty == null ? null : Math.max(0, Math.min(1, +sig.uncertainty)),
  };
  let mode = "idle";
  if (s.speaking) mode = "speaking";
  else if (s.listening) mode = "listening";
  else if (s.reasoning) mode = "reasoning";
  else if (s.debating) mode = "disagreement";
  else if (s.executing > 0.05) mode = "executing";
  else if (s.learning) mode = "learning";
  const P = { // breathRate multiplies the idle pace; depth scales the amplitude; stillness damps secondary motion
    idle: { breathRate: 0.94, breathDepth: 1.10, stillness: 0 },
    listening: { breathRate: 0.90, breathDepth: 0.85, stillness: 0.65 },
    speaking: { breathRate: 1.05, breathDepth: 0.90, stillness: 0.2 },
    reasoning: { breathRate: 1.25, breathDepth: 0.85, stillness: 0.25 },
    disagreement: { breathRate: 1.10, breathDepth: 0.90, stillness: 0.3 },
    executing: { breathRate: 1.05, breathDepth: 0.92, stillness: 0.45 },
    learning: { breathRate: 1.0, breathDepth: 1.0, stillness: 0.1 },
  }[mode];
  return {
    mode, ...P,
    neural: s.executing > 0.05 ? 0.35 + 0.65 * s.executing : (s.speaking ? 0.2 : 0),   // intensity along the real records involved
    brain: s.reasoning ? 1 : 0,                                                          // localized activity in the brain while a request is out
    disagreement: s.debating ? 1 : 0,
    learning: s.learning ? 1 : 0,
    attention: s.listening ? 0.8 : (s.selected ? 0.55 : 0),
    uncertainty: s.uncertainty == null ? 0 : 1 - Math.min(1, Math.abs(s.uncertainty - 0.5) * 2),   // 1 at 50%, 0 at certainty
  };
}

// The breath: asymmetric (inhale ~40%, exhale ~60% with a short rest), its period drawn afresh each
// cycle between 4 and 7 s at idle, with jitter inside the cycle. Weight shift and head/finger micro-motion
// run on their own incommensurate clocks, so nothing locks to the breath.
export function breathCurve(u, f) {
  if (u < f) return 0.5 - 0.5 * Math.cos(Math.PI * u / f);
  return 0.5 + 0.5 * Math.cos(Math.PI * Math.min(1, (u - f) / (1 - f) * 1.1));
}
export class Embody {
  constructor(seed = 7) {
    this.s = seed >>> 0 || 1; this.u = 0; this.f = 0.4; this.T = this._period();
    this.rate = 1; this.depth = 1; this.still = 0; this.b = 0; this.v = 0; this.bAbd = 0; this.glow = 0; this.front = 0;
    this.t = 0; this.hold = null; this.shiftPh = 1.3; this.cycles = 0; this.sec = [0, 0, 0, 0];
  }
  rand() { let s = this.s; s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0; this.s = s; return s / 4294967296; }
  _period() { return 4 + 3 * (this.rand() + this.rand() + this.rand()) / 3; }   // 4..7 s, centred near 5.5
  reset() { this.u = 0; this.b = 0; this.glow = 0; }
  step(dt, cog, reduced = false) {
    dt = Math.max(0, Math.min(0.1, dt)); this.t += dt;
    const k = (tau) => 1 - Math.exp(-dt / tau);
    this.rate += (cog.breathRate - this.rate) * k(1.5); this.depth += (cog.breathDepth - this.depth) * k(1.2); this.still += (cog.stillness - this.still) * k(0.8);
    const jit = 1 + 0.07 * Math.sin(this.t * 0.83 + 1.7) + 0.04 * Math.sin(this.t * 1.91);
    this.u += dt * this.rate * jit / this.T;
    if (this.hold != null) this.u = this.hold;
    if (this.u >= 1) { this.u -= 1; this.T = this._period(); this.f = 0.38 + 0.04 * this.rand(); this.cycles++; }
    const prev = this.b;
    this.b = breathCurve(this.u, this.f);
    this.bAbd = breathCurve(((this.u - 0.06) % 1 + 1) % 1, this.f);
    if (dt > 0) this.v += ((this.b - prev) / dt - this.v) * 0.3;
    this.glow = Math.max(this.b, this.glow * Math.exp(-dt / 1.3));                // light rises with the inhale and settles slowly
    this.front = this.u < this.f ? 1.1 * this.u / this.f : 1.1 + (this.u - this.f) * 0.5;
    const t = this.t, calm = 1 - 0.7 * this.still, sc = reduced ? 0.33 : 1;
    this.shiftPh += dt * 6.2832 / (12 + 2 * Math.sin(t * 0.05));                   // a weight shift every ~10-14 s
    this.sec = [
      sc * calm * 0.034 * (Math.sin(t * 0.31 + 1.3) + 0.6 * Math.sin(t * 0.77 + 0.2)),     // head yaw
      sc * calm * 0.022 * (Math.sin(t * 0.43 + 0.4) + 0.5 * Math.sin(t * 1.07 + 2.1)),     // head pitch
      sc * Math.sin(this.shiftPh),                                                          // weight shift
      sc * (0.5 + 0.5 * Math.sin(t * 0.37 + 0.9)) * (0.75 + 0.25 * Math.sin(t * 1.3)),      // finger curl
    ];
    this.amp = this.depth * (reduced ? 0.33 : 1);
    return this;
  }
}

export function basis(eye, f) {   // right = forward × world up; up = right × forward
  const rl = Math.hypot(f[2], f[0]) || 1, r = [-f[2] / rl, 0, f[0] / rl];
  const u = [r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0]];
  return { eye, f, r, u };
}

export function morphAt(mixv, seed) { // must match stagger() in VS_POINTS
  let t = Math.max(0, Math.min(1, mixv * 1.7 - seed * 0.7));
  return t * t * (3 - 2 * t);
}
// Where a particle is part-way through a morph, mirroring the vertex shader (without its small drift): a gentle
// arc, bowed sideways and lifted. With reduced motion and a form change it is a snap at the half-way point, and
// with reduced motion alone there is no arc.
export function placeAt(f, t, i, seed, mixv, reduced, xfade, out) {
  const snap = reduced && xfade, m = snap ? (mixv < 0.5 ? 0 : 1) : morphAt(mixv, seed), mid = snap ? 0 : Math.sin(m * 3.14159);
  const dx = t[i * 3] - f[i * 3], dy = t[i * 3 + 1] - f[i * 3 + 1], dz = t[i * 3 + 2] - f[i * 3 + 2];
  out[0] = f[i * 3] + dx * m; out[1] = f[i * 3 + 1] + dy * m; out[2] = f[i * 3 + 2] + dz * m;
  if (!reduced && mid > 0) {
    const L = Math.hypot(dx, dy, dz), al = Math.hypot(dx, dz), sg = (Math.fround(Math.fround(seed) * 37) % 1) > 0.5 ? 1 : -1;
    if (al > 1e-4) { out[0] += (-dz / al) * sg * 0.19 * L * mid; out[2] += (dx / al) * sg * 0.19 * L * mid; }
    else out[0] += sg * 0.19 * L * mid;
    out[1] += 0.09 * L * mid;
  }
  return out;
}

function compile(gl, vs, fs) {
  const p = gl.createProgram();
  for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
    const s = gl.createShader(type);
    gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    gl.attachShader(p, s);
  }
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
  const u = {};
  const n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
  for (let i = 0; i < n; i++) { const name = gl.getActiveUniform(p, i).name; u[name] = gl.getUniformLocation(p, name); }
  return { p, u };
}

// ---------------------------------------------------------------- matrices
export function perspective(fovy, aspect, near, far) {
  const f = 1 / Math.tan(fovy / 2), nf = 1 / (near - far);
  return new Float32Array([f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0]);
}
export function lookAt(eye, target, up = [0, 1, 0]) {
  let zx = eye[0] - target[0], zy = eye[1] - target[1], zz = eye[2] - target[2];
  let l = Math.hypot(zx, zy, zz); zx /= l; zy /= l; zz /= l;
  let xx = up[1] * zz - up[2] * zy, xy = up[2] * zx - up[0] * zz, xz = up[0] * zy - up[1] * zx;
  l = Math.hypot(xx, xy, xz); xx /= l; xy /= l; xz /= l;
  const yx = zy * xz - zz * xy, yy = zz * xx - zx * xz, yz = zx * xy - zy * xx;
  return new Float32Array([xx, yx, zx, 0, xy, yy, zy, 0, xz, yz, zz, 0,
    -(xx * eye[0] + xy * eye[1] + xz * eye[2]), -(yx * eye[0] + yy * eye[1] + yz * eye[2]), -(zx * eye[0] + zy * eye[1] + zz * eye[2]), 1]);
}
export function frustum(l, r, b, t, near, far) {
  const nf = 1 / (near - far);
  return new Float32Array([2 * near / (r - l), 0, 0, 0, 0, 2 * near / (t - b), 0, 0,
    (r + l) / (r - l), (t + b) / (t - b), (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0]);
}
// Head-coupled perspective: the screen as a window. The eye moves with the viewer's head, the view keeps its
// direction, and the frustum skews so the plane through the target stays exactly where it was on the screen: what
// is nearer than it slides against the head, what is further slides with it. head: { x, y, z } in -1..1, from the
// head tracker (z: leaning in); 0 is the plain symmetric view.
export const HEAD_REACH = { x: 0.35, y: 0.3, z: 0.15 };   // share of the window's half-width, half-height and distance
export function offAxis(eye, target, head, fovy, aspect, near, far) {
  const f0 = target.map((v, i) => v - eye[i]), D = Math.hypot(...f0), f = f0.map(v => v / D);
  let r = [-f[2], 0, f[0]]; const rn = Math.hypot(...r) || 1; r = r.map(v => v / rn);       // right of the view, level
  const u = [r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0]];
  const hh = D * Math.tan(fovy / 2), hw = hh * aspect;
  const hx = head.x * hw * HEAD_REACH.x, hy = head.y * hh * HEAD_REACH.y, hz = head.z * D * HEAD_REACH.z;
  const e = eye.map((v, i) => v + r[i] * hx + u[i] * hy + f[i] * hz), d = D - hz, k = near / d;
  return { eye: e, view: lookAt(e, e.map((v, i) => v + f[i])),
           proj: frustum((-hw - hx) * k, (hw - hx) * k, (-hh - hy) * k, (hh - hy) * k, near, far) };
}
export function project(m, x, y, z) { // m = proj*view (column-major)
  const cx = m[0] * x + m[4] * y + m[8] * z + m[12], cy = m[1] * x + m[5] * y + m[9] * z + m[13];
  const cw = m[3] * x + m[7] * y + m[11] * z + m[15];
  return [cx / cw, cy / cw, cw];
}
export function mul(a, b) {
  const o = new Float32Array(16);
  for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) {
    o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] + a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3];
  }
  return o;
}

// ---------------------------------------------------------------- camera
export class Camera {
  constructor() {
    this.theta = 0.0; this.phi = 1.42; this.radius = 3.3; this.target = [0, 0.05, 0];
    this.vt = 0; this.vp = 0; this.fly = null; this.auto = true; this.still = false; this.idleSince = performance.now();
  }
  frame(theta, phi, radius, target, ms = 1400) {
    this.fly = { t0: performance.now(), ms, from: [this.theta, this.phi, this.radius, ...this.target],
                 to: [theta ?? this.theta, phi ?? this.phi, radius ?? this.radius, ...(target ?? this.target)] };
  }
  update(dt) {
    const now = performance.now();
    if (this.fly) {
      const k = Math.min(1, (now - this.fly.t0) / this.fly.ms), e = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
      const v = this.fly.from.map((a, i) => a + (this.fly.to[i] - a) * e);
      [this.theta, this.phi, this.radius] = v; this.target = v.slice(3);
      if (k >= 1) this.fly = null;
    }
    this.theta += this.vt; this.phi += this.vp; this.vt *= 0.9; this.vp *= 0.9;
    if (this.auto && !this.still && now - this.idleSince > 6000 && !this.fly) this.theta += dt * 0.045;
    this.phi = Math.max(0.15, Math.min(Math.PI - 0.15, this.phi));
    this.radius = Math.max(0.35, Math.min(9, this.radius));
  }
  eye() {
    const s = Math.sin(this.phi);
    return [this.target[0] + this.radius * s * Math.sin(this.theta), this.target[1] + this.radius * Math.cos(this.phi),
            this.target[2] + this.radius * s * Math.cos(this.theta)];
  }
  touch() { this.idleSince = performance.now(); this.fly = null; }
}

// ---------------------------------------------------------------- renderer
export class Renderer {
  constructor(canvas) {
    const gl = canvas.getContext("webgl2", { antialias: true, alpha: false, powerPreference: "high-performance" });
    if (!gl) throw new Error("WebGL2 is not available in this browser");
    this.gl = gl; this.canvas = canvas;
    this.pts = compile(gl, VS_POINTS, FS_POINTS);
    this.lin = compile(gl, VS_LINES, FS_LINES);
    this.bg = compile(gl, VS_BG, FS_BG);
    this.bgVao = gl.createVertexArray(); gl.bindVertexArray(this.bgVao);
    const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    this.hand = compile(gl, VS_HAND, FS_HAND);
    this.lens = compile(gl, VS_BG, FS_LENS);
    this.handLines = null; this.handPts = null; this.room = null;
    this.immersive = false; this.showRoom = true; this.head = { yaw: 0, pitch: -0.06 };
    this.parallax = { x: 0, y: 0, z: 0 };   // the viewer's head, for head-coupled perspective (offAxis)
    this.onEye = null;                      // called on every drawn frame, once the camera has moved and before anything is drawn
    this.viewer = [0, 0.7, 2.45]; this.ipd = 0.064;
    this.state = gl.createTexture();
    this.layers = {}; this.lines = null; this.floor = null;
    this.mix = 1; this.morphStart = 0; this.morphMs = 2400;
    this.camera = new Camera(); this.scale = 1; this.light = 1; this.breath = true; this.flow = 0; this.subFollow = 1; this.subLight = 1;
    this.embody = new Embody(); this.cog = cognitiveState({}); this.waves = []; this.humanW = 0; this.fromW = 0;
    this.tint = [1.2, 0.78, 0.52]; this.reduced = false; this.awakenAt = null; this.awake = 1; this.attn = [0, 0, 0]; this.unc = [-1, 0]; this.clock = 0;
    this.frames = []; this.drawMs = 0; this.xfade = false; this.floorOn = true; this.floorK = 1;
  }

  setStateTexture(data, w, h) {
    const gl = this.gl;
    gl.bindTexture(gl.TEXTURE_2D, this.state);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, data);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
  }

  // layer: {from, to, seed, size, color, ref} typed arrays; count
  setLayer(name, a) {
    const gl = this.gl;
    const L = this.layers[name] || (this.layers[name] = { vao: gl.createVertexArray(), bufs: {} });
    gl.bindVertexArray(L.vao);
    const put = (key, loc, data, comps) => {
      const buf = L.bufs[key] || (L.bufs[key] = gl.createBuffer());
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.bufferData(gl.ARRAY_BUFFER, data, gl.DYNAMIC_DRAW);
      gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, comps, gl.FLOAT, false, 0, 0);
    };
    put("from", 0, a.from, 3); put("to", 1, a.to, 3); put("seed", 2, a.seed, 1); put("size", 3, a.size, 1);
    put("color", 4, a.color, 3); put("ref", 5, a.ref, 1);
    if (a.normal) { put("normal", 6, a.normal, 3); put("info", 7, a.info, 4); put("anat", 8, a.anat, 4); }
    L.count = a.seed.length; L.cpu = a;
  }
  // the look of a layer's structure in the form it leaves and the form it enters (see lookFor in mayank-forms.js),
  // and which record each particle belongs to in the new form
  setLook(name, look) {
    const gl = this.gl, L = this.layers[name];
    gl.bindVertexArray(L.vao);
    const put = (key, loc, data, comps) => {
      const buf = L.bufs[key] || (L.bufs[key] = gl.createBuffer());
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.bufferData(gl.ARRAY_BUFFER, data, gl.DYNAMIC_DRAW);
      gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, comps, gl.FLOAT, false, 0, 0);
    };
    put("lookFA", 9, look.fa, 4); put("lookFB", 10, look.fb, 4); put("lookTA", 11, look.ta, 4); put("lookTB", 12, look.tb, 4); put("refT", 13, look.refT, 1);
    look.same = false; L.look = look;
  }
  setRef(name, ref) {
    const gl = this.gl, L = this.layers[name];
    gl.bindBuffer(gl.ARRAY_BUFFER, L.bufs.ref); gl.bufferSubData(gl.ARRAY_BUFFER, 0, ref);
    L.cpu.ref = ref;
  }
  // new per-particle delays (the order a morph sweeps in); only changed while the layer is at rest or about to move
  setSeeds(name, seed) {
    const gl = this.gl, L = this.layers[name];
    gl.bindBuffer(gl.ARRAY_BUFFER, L.bufs.seed); gl.bufferSubData(gl.ARRAY_BUFFER, 0, seed);
    L.cpu.seed = seed;
  }
  updateTargets(name, from, to) {
    const gl = this.gl, L = this.layers[name];
    gl.bindBuffer(gl.ARRAY_BUFFER, L.bufs.from); gl.bufferSubData(gl.ARRAY_BUFFER, 0, from);
    gl.bindBuffer(gl.ARRAY_BUFFER, L.bufs.to); gl.bufferSubData(gl.ARRAY_BUFFER, 0, to);
    L.cpu.from = from; L.cpu.to = to;
  }
  updateColors(name, color) {
    const gl = this.gl, L = this.layers[name];
    gl.bindBuffer(gl.ARRAY_BUFFER, L.bufs.color); gl.bufferSubData(gl.ARRAY_BUFFER, 0, color);
    L.cpu.color = color;
  }
  setLines(from, to, color, alphaFrom) {
    const gl = this.gl;
    const L = this.lines || (this.lines = { vao: gl.createVertexArray(), bufs: [gl.createBuffer(), gl.createBuffer(), gl.createBuffer(), gl.createBuffer()] });
    gl.bindVertexArray(L.vao);
    [[from, 3], [to, 3], [color, 4], [alphaFrom || new Float32Array(from.length / 3).fill(1), 1]].forEach(([d, c], i) => {
      gl.bindBuffer(gl.ARRAY_BUFFER, L.bufs[i]); gl.bufferData(gl.ARRAY_BUFFER, d, gl.DYNAMIC_DRAW);
      gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, c, gl.FLOAT, false, 0, 0);
    });
    L.count = from.length / 3;
  }
  setFloor(from, to, color) { // same program as lines, its own buffers
    const gl = this.gl;
    const L = this.floor || (this.floor = { vao: gl.createVertexArray(), bufs: [gl.createBuffer(), gl.createBuffer(), gl.createBuffer()] });
    gl.bindVertexArray(L.vao);
    [[from, 3], [to, 3], [color, 4]].forEach(([d, c], i) => {
      gl.bindBuffer(gl.ARRAY_BUFFER, L.bufs[i]); gl.bufferData(gl.ARRAY_BUFFER, d, gl.DYNAMIC_DRAW);
      gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, c, gl.FLOAT, false, 0, 0);
    });
    L.count = from.length / 3;
  }

  _lineBuf(slot, from, color) {
    const gl = this.gl;
    const L = this[slot] || (this[slot] = { vao: gl.createVertexArray(), bufs: [gl.createBuffer(), gl.createBuffer(), gl.createBuffer()] });
    gl.bindVertexArray(L.vao);
    [[from, 3], [from, 3], [color, 4]].forEach(([d, c], i) => {
      gl.bindBuffer(gl.ARRAY_BUFFER, L.bufs[i]); gl.bufferData(gl.ARRAY_BUFFER, d, gl.DYNAMIC_DRAW);
      gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, c, gl.FLOAT, false, 0, 0);
    });
    L.count = from.length / 3;
  }
  setRoom(from, color) { this._lineBuf("room", from, color); }
  setHands(bones, boneColor, joints, jointColor) {
    this._lineBuf("handLines", bones, boneColor);
    const gl = this.gl;
    const P = this.handPts || (this.handPts = { vao: gl.createVertexArray(), bufs: [gl.createBuffer(), gl.createBuffer()] });
    gl.bindVertexArray(P.vao);
    [[joints, 3], [jointColor, 4]].forEach(([d, c], i) => {
      gl.bindBuffer(gl.ARRAY_BUFFER, P.bufs[i]); gl.bufferData(gl.ARRAY_BUFFER, d, gl.DYNAMIC_DRAW);
      gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, c, gl.FLOAT, false, 0, 0);
    });
    P.count = joints.length / 3;
  }
  clearHands() { if (this.handLines) this.handLines.count = 0; if (this.handPts) this.handPts.count = 0; }
  // a belief's change travelling along a rests_on link to what rests on it (soft discs, drawn over the field)
  setPulses(points, colors) {
    const gl = this.gl;
    const P = this.pulsePts || (this.pulsePts = { vao: gl.createVertexArray(), bufs: [gl.createBuffer(), gl.createBuffer()] });
    gl.bindVertexArray(P.vao);
    [[points, 3], [colors, 4]].forEach(([d, c], i) => {
      gl.bindBuffer(gl.ARRAY_BUFFER, P.bufs[i]); gl.bufferData(gl.ARRAY_BUFFER, d, gl.DYNAMIC_DRAW);
      gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, c, gl.FLOAT, false, 0, 0);
    });
    P.count = points.length / 3;
  }
  clearPulses() { if (this.pulsePts) this.pulsePts.count = 0; }
  // where peaks stood before a change: a ring at the old height and a dashed line down to the peak (over the field)
  setGhosts(lines, lineColor, rings, ringColor) {
    this._lineBuf("ghostLines", lines, lineColor);
    const gl = this.gl;
    const P = this.ghostPts || (this.ghostPts = { vao: gl.createVertexArray(), bufs: [gl.createBuffer(), gl.createBuffer()] });
    gl.bindVertexArray(P.vao);
    [[rings, 3], [ringColor, 4]].forEach(([d, c], i) => {
      gl.bindBuffer(gl.ARRAY_BUFFER, P.bufs[i]); gl.bufferData(gl.ARRAY_BUFFER, d, gl.DYNAMIC_DRAW);
      gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, c, gl.FLOAT, false, 0, 0);
    });
    P.count = rings.length / 3;
  }
  clearGhosts() { if (this.ghostLines) this.ghostLines.count = 0; if (this.ghostPts) this.ghostPts.count = 0; }

  // the immersive preview's head: where the viewer stands and looks
  headBasis() {
    const { yaw, pitch } = this.head;
    const f = [Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), -Math.cos(yaw) * Math.cos(pitch)];
    return basis(this.viewer, f);
  }
  // the orbit camera's basis, for placing hands in front of it
  cameraBasis() {
    const eye = this.camera.eye(), t = this.camera.target;
    const f = [t[0] - eye[0], t[1] - eye[1], t[2] - eye[2]], n = Math.hypot(...f);
    return basis(eye, f.map(v => v / n));
  }

  // fade: this is a change of form (so, under reduced motion, a quick crossfade instead of anything travelling)
  startMorph(ms = 2400, fade = false) {
    this.mix = 0; this.morphStart = performance.now(); this.morphMs = ms; this.fromW = this.humanW; this.xfade = fade;
    if (!fade) this._lookSame();   // a move within one form (a pulled record, a rebuild) keeps the structure looking as it does
  }
  _lookSame() {
    const L = this.layers.substrate, k = L && L.look; if (!k || k.same) return;
    const gl = this.gl; gl.bindVertexArray(L.vao);
    for (const [key, data] of [["lookFA", k.ta], ["lookFB", k.tb], ["ref", k.refT]]) { gl.bindBuffer(gl.ARRAY_BUFFER, L.bufs[key]); gl.bufferSubData(gl.ARRAY_BUFFER, 0, data); }
    k.fa = k.ta; k.fb = k.tb; k.same = true; L.cpu.ref = k.refT;
  }
  // the body's weight: it fades out as the particles leave the human form and back in as they return; a
  // rebuild that stays human keeps it at 1, so breathing never pops
  _humanWeight() {
    const k = this.mix;
    return this.breath ? this.fromW + (1 - this.fromW) * ss(0.62, 1, k) : this.fromW * (1 - ss(0.08, 0.62, k));   // the breath fades as the body dissolves
  }
  awaken() { this.awakenAt = performance.now(); this.awake = 0; this.embody.reset(); }
  // a real event in flight: kind 0 a wave down from the head (speech), kind 1 a pulse out along the nervous tree
  pulseWave(kind, strength = 0.8) { this.waves.push({ t0: this.clock, s: strength, kind }); if (this.waves.length > 6) this.waves.shift(); }
  clearWaves() { this.waves.length = 0; }
  get morphing() { return this.mix < 1; }

  // Reading clientWidth makes the browser lay the page out on the spot, so it is read only when the canvas's box
  // may have changed (an observer says so), or the pixel ratio did: not on every frame, and so not on the first
  // frame after a click has changed the page around it.
  resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2), c = this.canvas;
    if (!this._ro && typeof ResizeObserver === "function") {
      this._ro = new ResizeObserver(() => { this._sized = false; });
      try { this._ro.observe(c); } catch (_) { this._ro = null; }
    }
    if (this._ro && this._sized && this._dpr === dpr) return;
    const w = Math.floor(c.clientWidth * dpr), h = Math.floor(c.clientHeight * dpr);
    if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
    this.dpr = dpr; this._dpr = dpr; this._sized = true;
  }

  matrices() {
    const c = this.canvas, aspect = c.width / Math.max(1, c.height), h = this.parallax;
    if (h && (h.x || h.y || h.z) && !this.immersive) {          // the viewer's head moves the window's eye
      const o = offAxis(this.camera.eye(), this.camera.target, h, 0.62, aspect, 0.02, 60);
      this.proj = o.proj; this.view = o.view;
    } else {
      this.proj = perspective(0.62, aspect, 0.02, 60);
      this.view = lookAt(this.camera.eye(), this.camera.target);
    }
    this.pv = mul(this.proj, this.view);
    return this.pv;
  }

  draw(t, dt) {
    const gl = this.gl, t0 = performance.now(), W = this.canvas.width, H = this.canvas.height;
    this.resize();
    this.camera.update(dt);
    if (this.onEye) this.onEye();
    if (this.mix < 1) this.mix = Math.min(1, (performance.now() - this.morphStart) / this.morphMs);
    this.clock = t; this.humanW = this._humanWeight();
    this.floorK += ((this.floorOn ? 1 : 0) - this.floorK) * (1 - Math.exp(-dt / 0.35));   // the instrument floor eases in and out with the form
    this.embody.step(dt, this.cog, this.reduced);
    if (this.awakenAt != null) this.awake = ss(0, this.reduced ? 700 : 1700, performance.now() - this.awakenAt);
    if (this.immersive) {
      const half = Math.floor(W / 2), b = this.headBasis(), proj = perspective(1.05, half / Math.max(1, H), 0.02, 60);
      this.eyes = [-1, 1].map(side => {
        const eye = b.eye.map((v, i) => v + b.r[i] * side * this.ipd / 2);
        const view = lookAt(eye, eye.map((v, i) => v + b.f[i]));
        return { view, proj, vp: [side < 0 ? 0 : half, 0, half, H] };
      });
      this.proj = proj; this.view = this.eyes[0].view; this.pv = mul(proj, this.view);
      for (const e of this.eyes) this.drawScene(t, e.view, e.proj, e.vp, true);
    } else {
      this.matrices(); this.eyes = null;
      this.drawScene(t, this.view, this.proj, [0, 0, W, H], false);
    }
    this.drawMs = this.drawMs * 0.9 + (performance.now() - t0) * 0.1;
  }

  drawScene(t, view, proj, vp, lens) {
    const gl = this.gl;
    gl.viewport(...vp); gl.enable(gl.SCISSOR_TEST); gl.scissor(...vp);
    gl.disable(gl.DEPTH_TEST); gl.depthMask(false); gl.disable(gl.BLEND);
    gl.useProgram(this.bg.p);
    gl.uniform1f(this.bg.u.uTime, t); gl.uniform2f(this.bg.u.uRes, vp[2], vp[3]); gl.uniform1f(this.bg.u.uAwake, this.awake);
    gl.bindVertexArray(this.bgVao); gl.drawArrays(gl.TRIANGLES, 0, 3);

    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); // additive: structure and relations glow
    gl.useProgram(this.lin.p);
    gl.uniformMatrix4fv(this.lin.u.uProj, false, proj); gl.uniformMatrix4fv(this.lin.u.uView, false, view);
    gl.uniform1f(this.lin.u.uMix, 1); gl.uniform1f(this.lin.u.uAwake, this.awake);
    gl.uniform1f(this.lin.u.uXfade, this.xfade ? 1 : 0); gl.uniform1f(this.lin.u.uReduced, this.reduced ? 1 : 0);
    if (this.immersive && this.showRoom && this.room) { gl.bindVertexArray(this.room.vao); gl.drawArrays(gl.LINES, 0, this.room.count); }
    if (this.floor && this.floorK > 0.01) { gl.uniform1f(this.lin.u.uAwake, this.awake * this.floorK); gl.bindVertexArray(this.floor.vao); gl.drawArrays(gl.LINES, 0, this.floor.count); gl.uniform1f(this.lin.u.uAwake, this.awake); }
    if (this.lines && this.lines.count) { gl.uniform1f(this.lin.u.uMix, this.mix); gl.bindVertexArray(this.lines.vao); gl.drawArrays(gl.LINES, 0, this.lines.count); }

    gl.useProgram(this.pts.p);
    const u = this.pts.u;
    gl.uniformMatrix4fv(u.uProj, false, proj); gl.uniformMatrix4fv(u.uView, false, view);
    gl.uniform1f(u.uTime, t); gl.uniform1f(u.uMix, this.mix);
    const E = this.embody, cg = this.cog, tg = this.camera.target;
    gl.uniform1f(u.uXfade, this.xfade ? 1 : 0); gl.uniform1f(u.uBody, this.humanW); gl.uniform1f(u.uBA, E.amp); gl.uniform1f(u.uAwake, this.awake); gl.uniform1f(u.uReduced, this.reduced ? 1 : 0);
    const ex = -(view[0] * view[12] + view[1] * view[13] + view[2] * view[14]), ey = -(view[4] * view[12] + view[5] * view[13] + view[6] * view[14]), ez = -(view[8] * view[12] + view[9] * view[13] + view[10] * view[14]);
    gl.uniform3f(u.uEye, ex, ey, ez); gl.uniform3f(u.uTint, this.tint[0], this.tint[1], this.tint[2]); gl.uniform1f(u.uFocus, Math.hypot(ex - tg[0], ey - tg[1], ez - tg[2]));
    gl.uniform4f(u.uB0, E.b, E.v, E.bAbd, E.glow); gl.uniform4f(u.uB1, E.front, 0, 0, 0);
    gl.uniform4f(u.uSec, E.sec[0], E.sec[1], E.sec[2], E.sec[3]); gl.uniform4f(u.uAttn, this.attn[0], this.attn[1], this.attn[2], 0);
    gl.uniform4f(u.uCog, cg.neural, cg.brain, cg.disagreement, E.still); gl.uniform2f(u.uUnc, this.unc[0], this.unc[1]);
    const wv = new Float32Array(24);
    this.waves = this.waves.filter(w => this.clock - w.t0 < 2.2);
    this.waves.forEach((w, i) => { wv.set([w.t0, w.s, w.kind, 0], i * 4); });
    gl.uniform4fv(u["uWaves[0]"], wv);
    gl.uniform1f(u.uLight, this.light); gl.uniform1f(u.uFlow, this.flow); gl.uniform1f(u.uSubFollow, this.subFollow); gl.uniform1f(u.uSubLight, this.subLight);
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.state); gl.uniform1i(u.uState, 0);
    const pxScale = vp[3] / 900 * (this.immersive ? 0.7 : 1);
    if (this.layers.substrate) {
      gl.uniform1i(u.uIsEntity, 0); gl.uniform1f(u.uScale, 8.5 * this.scale * pxScale);
      gl.bindVertexArray(this.layers.substrate.vao); gl.drawArrays(gl.POINTS, 0, this.layers.substrate.count);
    }
    if (this.layers.entities) {
      gl.enable(gl.DEPTH_TEST); gl.depthMask(true); gl.clear(gl.DEPTH_BUFFER_BIT);
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      gl.uniform1i(u.uIsEntity, 1); gl.uniform1f(u.uScale, 12.0 * this.scale * pxScale);
      gl.vertexAttrib3f(6, 0, 0, 1); gl.vertexAttrib4f(7, 5, 0, 0, 0); gl.vertexAttrib4f(8, 0, 0, 0, 0);
      gl.vertexAttrib4f(9, 1, 1, 1, 1); gl.vertexAttrib4f(10, 1, 0, 0, 0); gl.vertexAttrib4f(11, 1, 1, 1, 1); gl.vertexAttrib4f(12, 1, 0, 0, 0); gl.vertexAttrib1f(13, -1);
      gl.bindVertexArray(this.layers.entities.vao); gl.drawArrays(gl.POINTS, 0, this.layers.entities.count);
    }
    if (this.ghostPts && this.ghostPts.count) {              // where the peaks stood before the change
      gl.disable(gl.DEPTH_TEST); gl.depthMask(false); gl.blendFunc(gl.ONE, gl.ONE);
      gl.useProgram(this.lin.p); gl.uniform1f(this.lin.u.uMix, 1);
      if (this.ghostLines.count) { gl.bindVertexArray(this.ghostLines.vao); gl.drawArrays(gl.LINES, 0, this.ghostLines.count); }
      gl.useProgram(this.hand.p);
      gl.uniformMatrix4fv(this.hand.u.uProj, false, proj); gl.uniformMatrix4fv(this.hand.u.uView, false, view);
      gl.uniform1f(this.hand.u.uSize, 56.0 * vp[3] / 900); gl.uniform1f(this.hand.u.uRing, 1);
      gl.bindVertexArray(this.ghostPts.vao); gl.drawArrays(gl.POINTS, 0, this.ghostPts.count);
      gl.uniform1f(this.hand.u.uRing, 0);
    }
    if (this.pulsePts && this.pulsePts.count) {              // propagation pulses, over the records they connect
      gl.disable(gl.DEPTH_TEST); gl.depthMask(false); gl.blendFunc(gl.ONE, gl.ONE);
      gl.useProgram(this.hand.p);
      gl.uniformMatrix4fv(this.hand.u.uProj, false, proj); gl.uniformMatrix4fv(this.hand.u.uView, false, view);
      gl.uniform1f(this.hand.u.uSize, 46.0 * vp[3] / 900);
      gl.bindVertexArray(this.pulsePts.vao); gl.drawArrays(gl.POINTS, 0, this.pulsePts.count);
    }
    if (this.handLines && this.handLines.count) {            // the simulated hands, over everything
      gl.disable(gl.DEPTH_TEST); gl.depthMask(false); gl.blendFunc(gl.ONE, gl.ONE);
      gl.useProgram(this.lin.p); gl.uniform1f(this.lin.u.uMix, 1);
      gl.bindVertexArray(this.handLines.vao); gl.drawArrays(gl.LINES, 0, this.handLines.count);
      gl.useProgram(this.hand.p);
      gl.uniformMatrix4fv(this.hand.u.uProj, false, proj); gl.uniformMatrix4fv(this.hand.u.uView, false, view);
      gl.uniform1f(this.hand.u.uSize, 9.0 * vp[3] / 900);
      gl.bindVertexArray(this.handPts.vao); gl.drawArrays(gl.POINTS, 0, this.handPts.count);
    }
    if (lens) {
      gl.disable(gl.DEPTH_TEST); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      gl.useProgram(this.lens.p); gl.uniform2f(this.lens.u.uRes, vp[2], vp[3]);
      gl.bindVertexArray(this.bgVao); gl.drawArrays(gl.TRIANGLES, 0, 3);
    }
    gl.disable(gl.SCISSOR_TEST);
  }

  // the record nearest a ray (for a pointing hand): smallest angle, within maxAngle
  pickRay(origin, dir, maxAngle = 0.045, filter = null) {
    const L = this.layers.entities; if (!L) return -1;
    let best = -1, ba = maxAngle;
    for (let i = 0; i < L.count; i++) {
      if (filter && !filter(i)) continue;
      const p = this.entityPos(i), v = [p[0] - origin[0], p[1] - origin[1], p[2] - origin[2]], d = Math.hypot(...v);
      if (d < 1e-6) continue;
      const a = Math.acos(Math.max(-1, Math.min(1, (v[0] * dir[0] + v[1] * dir[1] + v[2] * dir[2]) / d)));
      if (a < ba) { ba = a; best = i; }
    }
    return best;
  }

  // where entity i is right now (without the small drift), for picking and labels
  entityPos(i) {
    const L = this.layers.entities; if (!L) return [0, 0, 0];
    return placeAt(L.cpu.from, L.cpu.to, i, L.cpu.seed[i], this.mix, this.reduced, this.xfade, [0, 0, 0]);
  }
  currentPositions(name) {
    const L = this.layers[name], n = L.count, out = new Float32Array(n * 3), f = L.cpu.from, to = L.cpu.to, s = L.cpu.seed;
    const q = [0, 0, 0];
    for (let i = 0; i < n; i++) { placeAt(f, to, i, s[i], this.mix, this.reduced, this.xfade, q); out[i * 3] = q[0]; out[i * 3 + 1] = q[1]; out[i * 3 + 2] = q[2]; }
    return out;
  }
  toScreen(p) {
    const [x, y, w] = project(this.pv, p[0], p[1], p[2]);
    const c = this.canvas;
    return [(x * 0.5 + 0.5) * c.clientWidth, (1 - (y * 0.5 + 0.5)) * c.clientHeight, w];
  }
  pick(mx, my, radius = 16, filter = null) {
    const L = this.layers.entities; if (!L || !this.pv) return -1;   // no frame drawn yet: nothing is on screen to pick
    let best = -1, bd = radius * radius;
    for (let i = 0; i < L.count; i++) {
      if (filter && !filter(i)) continue;
      const [sx, sy, w] = this.toScreen(this.entityPos(i));
      if (w <= 0) continue;
      const d = (sx - mx) ** 2 + (sy - my) ** 2;
      if (d < bd) { bd = d; best = i; }
    }
    return best;
  }
}
