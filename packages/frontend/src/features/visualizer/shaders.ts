// GLSL Fragment Shaders for Audio-Reactive Visualizations
// Each shader receives uniforms: u_time, u_bass, u_mid, u_treble, u_beat, u_energy, u_peak, u_resolution
// Key-derived palette uniforms (docs/architecture/chroma-hue-mapping.md, Q5):
//   u_key_hue - 0..1, pitch class mapped along the circle of fifths
//   u_key_sat - 0..1, from mode and key confidence
//   u_key_conf - 0..1, raw key correlation
//   u_chroma_hue - 0..1 per-frame dominant-chroma hue (Tier 2), or -1 when inactive
// Declared per-shader below only if used, so unused uniforms are optimized out;
// ShaderCanvas sets all four every frame and WebGL drops the absent ones.
//
// Shared GLSL snippets, interpolated into the presets below:
// - OKLCH_TO_LINEAR_SRGB: Oklch -> linear sRGB (Bjorn Ottosson matrices).
//   Used by presets that sweep hue in perceptual space. Defined ONCE here —
//   do not duplicate the function inside a preset.
// - outputGrade(k): the shared finishing pass — a soft highlight rolloff
//   `1 - exp(-c*k)` (loud sections bloom instead of clipping to flat white,
//   preserving hue) plus +/-0.5 LSB hash dither AFTER the tonemap, the only
//   point where 1/255 is a real display level; it kills 8-bit banding in
//   smooth gradients. Every preset should run its finished `color` through
//   `${outputGrade(k)}` before gl_FragColor. k is the rolloff strength
//   (~1.2-1.4; higher = harder knee). See
//   docs/knowledge-library/creative/shader-color-science-2026.md.
const OKLCH_TO_LINEAR_SRGB = `
    vec3 oklch_to_linear_srgb(vec3 lch) {
      float L = lch.x; float C = lch.y; float H = radians(lch.z);
      float a = C * cos(H); float b = C * sin(H);
      float l_ = L + 0.3963377774 * a + 0.2158037573 * b;
      float m_ = L - 0.1055613458 * a - 0.0638541728 * b;
      float s_ = L - 0.0894841775 * a - 1.2914855480 * b;
      float l = l_ * l_ * l_;
      float m = m_ * m_ * m_;
      float s = s_ * s_ * s_;
      return vec3(
         4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s);
    }
`;

function outputGrade(strength: number): string {
  return `
      // Shared grade: soft highlight rolloff — loud sections bloom
      // instead of clipping to flat white, preserving hue.
      color = vec3(1.0) - exp(-color * ${strength});

      // Dither: +/-0.5 LSB hash noise after the tonemap kills 8-bit
      // banding in the smooth glow/vignette gradients.
      float dith = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
      color += (dith - 0.5) / 255.0;
`;
}

export const SHADER_PRESETS = {
  // ============================================================
  // ELECTRIC HORIZON — "The Signal Breaking Through the Noise"
  // Infinite dawn landscape, electric blue horizon, signal waves
  // ============================================================
  electricHorizon: `
    precision highp float;
    uniform float u_time;
    uniform float u_bass;
    uniform float u_mid;
    uniform float u_treble;
    uniform float u_beat;
    uniform float u_energy;
    uniform float u_peak;
    uniform vec2 u_resolution;

    // Simplex noise helper
    vec3 mod289(vec3 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
    vec2 mod289(vec2 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
    vec3 permute(vec3 x) { return mod289(((x*34.0)+1.0)*x); }
    float snoise(vec2 v) {
      const vec4 C = vec4(0.211324865405187, 0.366025403784439, -0.577350269189626, 0.024390243902439);
      vec2 i  = floor(v + dot(v, C.yy));
      vec2 x0 = v - i + dot(i, C.xx);
      vec2 i1 = (x0.x > x0.y) ? vec2(1.0, 0.0) : vec2(0.0, 1.0);
      vec4 x12 = x0.xyxy + C.xxzz;
      x12.xy -= i1;
      i = mod289(i);
      vec3 p = permute(permute(i.y + vec3(0.0, i1.y, 1.0)) + i.x + vec3(0.0, i1.x, 1.0));
      vec3 m = max(0.5 - vec3(dot(x0,x0), dot(x12.xy,x12.xy), dot(x12.zw,x12.zw)), 0.0);
      m = m*m; m = m*m;
      vec3 x = 2.0 * fract(p * C.www) - 1.0;
      vec3 h = abs(x) - 0.5;
      vec3 ox = floor(x + 0.5);
      vec3 a0 = x - ox;
      m *= 1.79284291400159 - 0.85373472095314 * (a0*a0 + h*h);
      vec3 g;
      g.x = a0.x * x0.x + h.x * x0.y;
      g.yz = a0.yz * x12.xz + h.yz * x12.yw;
      return 130.0 * dot(m, g);
    }

    void main() {
      vec2 uv = gl_FragCoord.xy / u_resolution.xy;
      vec2 p = uv * 2.0 - 1.0;
      p.x *= u_resolution.x / u_resolution.y;

      float t = u_time * 0.3;

      // Horizon line moves with bass; beats snap it up a notch —
      // quantized events read as "on the music", not "following" it
      float horizon = 0.2 + u_bass * 0.15 + u_beat * 0.06;

      // Electric signal waves
      float wave = 0.0;
      for (float i = 1.0; i <= 4.0; i++) {
        float freq = 8.0 * i + u_mid * 4.0;
        float amp = 0.03 / i;
        wave += sin(p.x * freq + t * i * 2.0) * amp * (1.0 + u_treble);
      }

      // Horizon glow
      float horizonGlow = exp(-abs(p.y - horizon - wave) * (8.0 - u_bass * 4.0));

      // Sky gradient (dawn colors)
      vec3 skyTop = vec3(0.02, 0.02, 0.08);
      vec3 skyMid = vec3(0.1, 0.05, 0.2);
      vec3 skyBot = vec3(0.3, 0.1, 0.4);
      vec3 sky = mix(skyBot, skyMid, smoothstep(-1.0, horizon, p.y));
      sky = mix(sky, skyTop, smoothstep(horizon + 0.5, 1.0, p.y));

      // Electric blue horizon line
      vec3 horizonColor = vec3(0.2, 0.5, 1.0) * horizonGlow * (1.0 + u_peak * 2.0);

      // Signal particles rising
      float particles = 0.0;
      for (float i = 0.0; i < 20.0; i++) {
        float px = fract(sin(i * 127.1) * 43758.5453) * 2.0 - 1.0;
        float py = fract(t * 0.1 + i * 0.05);
        float dist = length(vec2(p.x - px, p.y - py * 2.0 + 0.5));
        particles += 0.002 / (dist + 0.01) * (1.0 + u_energy);
      }

      // Beat flash — squared so the pulse snaps on the beat grid
      float beatFlash = u_beat * u_beat * 0.35 * exp(-abs(p.y - horizon) * 3.0);

      vec3 color = sky + horizonColor + vec3(0.1, 0.3, 0.8) * particles + vec3(0.5, 0.7, 1.0) * beatFlash;

      // Vignette
      float vig = 1.0 - dot(p * 0.5, p * 0.5);
      color *= vig;

      ${outputGrade(1.3)}
      gl_FragColor = vec4(color, 1.0);
    }
  `,

  // ============================================================
  // FOGGY NOIR — "Before the Fade"
  // Fog, reverb, warm sub-bass, nocturnal atmosphere
  // ============================================================
  foggyNoir: `
    precision highp float;
    uniform float u_time;
    uniform float u_bass;
    uniform float u_mid;
    uniform float u_treble;
    uniform float u_beat;
    uniform float u_energy;
    uniform float u_peak;
    uniform vec2 u_resolution;

    float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
    float noise(vec2 p) {
      vec2 i = floor(p); vec2 f = fract(p);
      f = f * f * (3.0 - 2.0 * f);
      return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
                 mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
    }
    float fbm(vec2 p) {
      float v = 0.0; float a = 0.5;
      for (int i = 0; i < 5; i++) { v += a * noise(p); p *= 2.0; a *= 0.5; }
      return v;
    }

    void main() {
      vec2 uv = gl_FragCoord.xy / u_resolution.xy;
      vec2 p = uv * 2.0 - 1.0;
      p.x *= u_resolution.x / u_resolution.y;

      float t = u_time * 0.2;

      // Layered fog — density and brightness both ride the energy
      // uniform so quiet sections sit back in the murk
      float fog = fbm(p * 2.0 + vec2(t, t * 0.5));
      fog += fbm(p * 4.0 - vec2(t * 0.7, t * 0.3)) * 0.5;
      fog *= 0.7 + u_bass * 0.5 + u_energy * 0.35;

      // Warm sub-bass glow at bottom — transient peaks punch it
      // harder so kick transients read through the fog
      float glow = exp(-abs(p.y + 0.5) * (2.0 - u_bass));
      vec3 warmGlow = vec3(0.8, 0.3, 0.1) * glow * (0.5 + u_bass + u_peak * 0.9);

      // Cool moonlight at top — cool contrast against the
      // warm sub-bass glow (critique: monochromatic warm palette)
      float coolGlow = exp(-abs(p.y - 0.7) * 3.0) * (0.3 + u_treble * 0.5);
      vec3 coolColor = vec3(0.2, 0.35, 0.6) * coolGlow * 0.4;

      // Cool fog color — overall level lifts with energy
      vec3 fogColor = mix(vec3(0.05, 0.07, 0.12), vec3(0.15, 0.12, 0.2), fog) * (0.7 + u_energy * 0.5);

      // Light shafts through fog
      float shafts = 0.0;
      for (float i = 0.0; i < 3.0; i++) {
        float x = sin(i * 2.0 + t) * 0.5;
        float shaft = exp(-abs(p.x - x) * (10.0 - u_mid * 5.0));
        shaft *= exp(-abs(p.y) * 2.0);
        shafts += shaft * 0.15 * (1.0 + u_mid);
      }

      // Beat pulse — squared for a quantized snap
      float pulse = u_beat * u_beat * 0.25;

      vec3 color = fogColor + warmGlow + coolColor + vec3(0.3, 0.4, 0.5) * shafts + vec3(0.2, 0.1, 0.05) * pulse;

      // Dark vignette
      float vig = 1.0 - dot(p * 0.7, p * 0.7);
      color *= vig * 1.2;

      ${outputGrade(1.3)}
      gl_FragColor = vec4(color, 1.0);
    }
  `,

  // ============================================================
  // NEON RAIN — "Learning How to Stay"
  // Rain-soaked neon, cyberpunk, exhausted atmosphere
  // ============================================================
  neonRain: `
    precision highp float;
    uniform float u_time;
    uniform float u_bass;
    uniform float u_mid;
    uniform float u_treble;
    uniform float u_beat;
    uniform float u_energy;
    uniform float u_peak;
    uniform vec2 u_resolution;

    float hash(float n) { return fract(sin(n) * 43758.5453123); }

    void main() {
      vec2 uv = gl_FragCoord.xy / u_resolution.xy;
      vec2 p = uv * 2.0 - 1.0;
      p.x *= u_resolution.x / u_resolution.y;

      float t = u_time;

      // Beat-quantized impulse: squared so the snap lands on the
      // beat grid (same idiom as electricHorizon/fireCrown). This is
      // the preset's only beat channel — rain surge, reflection
      // shimmer and sign flicker all ride it.
      float beatSnap = u_beat * u_beat;

      // Rain drops — a beat surge kicks streak speed and opacity so
      // the downpour visibly punches on the grid
      float rain = 0.0;
      for (float i = 0.0; i < 30.0; i++) {
        // Drop speed breathes with treble; a slow sine drift
        // adds wind so the streaks are not perfectly vertical
        // (critique: rigid lines read as a static screenshot)
        float speed = (0.5 + hash(i * 3.0) * 1.0) * (0.6 + u_treble * 0.8) * (1.0 + beatSnap * 0.7);
        float x = hash(i) * 2.0 - 1.0 + sin(t * 0.5 + i) * 0.05 * (0.5 + u_mid);
        float y = fract(hash(i + 100.0) - t * speed * 0.3);
        y = y * 2.0 - 1.0;
        float drop = 0.0;
        drop += 0.003 / (abs(p.x - x) + 0.001) * exp(-abs(p.y - y) * 20.0);
        rain += drop * (0.5 + u_mid * 0.5) * (1.0 + beatSnap * 0.5);
      }

      // Neon reflections on wet ground — use per-sign neon colors.
      // Beat shimmer: a hash-floored flicker makes the wet asphalt
      // glint on the beat without a steady strobe.
      float ground = 1.0 - smoothstep(-0.3, 0.0, p.y);
      vec3 neonReflect = vec3(0.0);
      for (float i = 0.0; i < 8.0; i++) {
        float nx = hash(i * 7.0) * 2.0 - 1.0;
        float dist = length(vec2(p.x - nx, p.y + 0.5));
        vec3 neonColor = vec3(hash(i * 3.0), 0.2 + hash(i * 5.0) * 0.3, 0.8 + hash(i * 7.0) * 0.2);
        float shimmer = 1.0 + beatSnap * 0.8 * hash(floor(t * 12.0) + i * 7.0);
        neonReflect += neonColor * exp(-dist * (4.0 - u_bass * 2.0)) * 0.15 * ground * shimmer;
      }

      // Background cyberpunk gradient — brightened so the scene is never solid black
      vec3 bg = mix(vec3(0.08, 0.04, 0.12), vec3(0.14, 0.06, 0.22), uv.y);

      // Neon signs — transient peaks brighten them; the beat flicker
      // below makes individual signs dip briefly on the grid
      float signGlow = 0.3 * (0.5 + u_energy + u_peak * 0.4);
      float signs = 0.0;
      for (float i = 0.0; i < 5.0; i++) {
        float sx = hash(i * 13.0) * 1.6 - 0.8;
        float sy = 0.2 + hash(i * 17.0) * 0.4;
        float dist = length(vec2(p.x - sx, p.y - sy));
        vec3 signColor = vec3(0.0, 0.8 + hash(i) * 0.2, 1.0);
        signs += exp(-dist * 8.0) * signGlow;
      }

      // Beat flicker — per-sign hash dip reads as a neon "buzz" on
      // the beat rather than a full-frame flash
      for (float i = 0.0; i < 5.0; i++) {
        float sx = hash(i * 13.0) * 1.6 - 0.8;
        float sy = 0.2 + hash(i * 17.0) * 0.4;
        float dist = length(vec2(p.x - sx, p.y - sy));
        float dip = beatSnap * 0.35 * hash(floor(t * 15.0) + i * 11.0);
        signs -= exp(-dist * 8.0) * signGlow * dip;
      }

      // Bass pulse
      float bassPulse = u_bass * 0.15 * exp(-abs(p.y + 0.3) * 2.0);

      // Subtle beat sheen ties the surge together
      vec3 beatSheen = vec3(0.15, 0.35, 0.6) * beatSnap * 0.12;

      vec3 color = bg + vec3(0.4, 0.6, 1.0) * rain + neonReflect + vec3(0.0, 0.9, 1.0) * signs + vec3(0.6, 0.25, 0.15) * bassPulse + beatSheen;

      // Scanlines
      color *= 0.95 + 0.05 * sin(gl_FragCoord.y * 2.0);

      ${outputGrade(1.3)}
      gl_FragColor = vec4(color, 1.0);
    }
  `,

  // ============================================================
  // NEON GRID — "System Override"
  // Retro-futuristic, grid, glitch, aggressive
  // ============================================================
  neonGrid: `
    precision highp float;
    uniform float u_time;
    uniform float u_bass;
    uniform float u_mid;
    uniform float u_treble;
    uniform float u_beat;
    uniform float u_energy;
    uniform float u_peak;
    uniform vec2 u_resolution;

    float hash(float n) { return fract(sin(n) * 43758.5453); }

    void main() {
      vec2 uv = gl_FragCoord.xy / u_resolution.xy;
      vec2 p = uv * 2.0 - 1.0;
      p.x *= u_resolution.x / u_resolution.y;

      float t = u_time;

      // Perspective grid (receding to horizon)
      float horizon = 0.3;
      vec2 gp = vec2(p.x, p.y - horizon);
      float perspective = 1.0 / (abs(gp.y) + 0.1);
      vec2 gridUV = vec2(gp.x * perspective, t * (0.3 + u_mid * 0.5) + perspective * 0.5);

      // Grid lines
      float grid = 0.0;
      float gridSize = 0.1 + u_bass * 0.05 + u_beat * 0.03;
      grid += (1.0 - smoothstep(0.0, gridSize, abs(fract(gridUV.x) - 0.5)));
      grid += (1.0 - smoothstep(0.0, gridSize, abs(fract(gridUV.y) - 0.5)));
      grid *= (1.0 - smoothstep(-0.5, horizon, p.y));

      // Glitch distortion
      float glitch = step(0.98, hash(floor(t * 10.0))) * u_beat;
      p.x += glitch * 0.1 * (hash(floor(t * 20.0)) - 0.5);

        // Neon grid color — calmer baseline so quiet sections
        // breathe instead of filling the frame (critique: dense)
        vec3 gridColor = vec3(0.0, 0.8, 1.0) * grid * (0.4 + u_energy * 1.0);

      // Secondary magenta grid
      vec2 gridUV2 = vec2(gp.x * perspective + 0.5, t * 0.3 + perspective * 0.3);
      float grid2 = 0.0;
      grid2 += (1.0 - smoothstep(0.0, gridSize * 1.5, abs(fract(gridUV2.x) - 0.5)));
      grid2 += (1.0 - smoothstep(0.0, gridSize * 1.5, abs(fract(gridUV2.y) - 0.5)));
      grid2 *= (1.0 - smoothstep(-0.5, horizon, p.y));
      vec3 gridColor2 = vec3(1.0, 0.0, 0.5) * grid2 * (0.3 + u_mid);

      // Sky / sun — transient peaks make the synthwave sun flare
      float sun = exp(-length(vec2(p.x, p.y - 0.6)) * (3.0 - u_bass * 2.0));
      vec3 sunColor = vec3(1.0, 0.3, 0.1) * sun * (0.85 + u_peak * 0.8);

      // Horizontal scan lines
      float scanline = 0.9 + 0.1 * sin(gl_FragCoord.y * 3.0 + t * 5.0);

      // Beat flash — transient peaks add a faint full-frame lift
      float flash = u_beat * 0.2 + u_peak * 0.06;

      vec3 color = gridColor + gridColor2 + sunColor + vec3(0.1) * flash;
      color *= scanline;

      // Dark background
      color += vec3(0.02, 0.01, 0.04) * (1.0 - grid * 0.5);

      ${outputGrade(1.3)}
      gl_FragColor = vec4(color, 1.0);
    }
  `,

  // ============================================================
  // FIRE CROWN — "Take the Crown"
  // Fire, triumphant, dark-to-light arc, burning
  // ============================================================
  fireCrown: `
    precision highp float;
    uniform float u_time;
    uniform float u_bass;
    uniform float u_mid;
    uniform float u_treble;
    uniform float u_beat;
    uniform float u_energy;
    uniform float u_peak;
    uniform vec2 u_resolution;

    float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
    float noise(vec2 p) {
      vec2 i = floor(p); vec2 f = fract(p);
      f = f * f * (3.0 - 2.0 * f);
      return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
                 mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
    }
    float fbm(vec2 p) {
      float v = 0.0; float a = 0.6;
      for (int i = 0; i < 6; i++) { v += a * noise(p); p *= 2.1; a *= 0.5; }
      return v;
    }

    void main() {
      vec2 uv = gl_FragCoord.xy / u_resolution.xy;
      vec2 p = uv * 2.0 - 1.0;
      p.x *= u_resolution.x / u_resolution.y;

      float t = u_time * 0.5;

      // Fire rising from bottom — mids bend the flame columns so the
      // fire leans and boils with the vocal/guitar body instead of
      // rising in rigid vertical sheets
      float fire = 0.0;
      for (float i = 0.0; i < 3.0; i++) {
        float offset = i * 0.3;
        vec2 fp = vec2(
          p.x * (2.0 + i) + u_mid * 0.5 * sin(p.y * 4.0 + t * 2.0 + i),
          p.y + 1.0 - t * 0.2 + offset
        );
        float n = fbm(fp * 3.0 + vec2(offset, 0.0));
        float flame = smoothstep(0.4, 0.8, n) * (1.0 - smoothstep(-0.8, 0.0, p.y));
        fire += flame * (0.5 + u_bass * 0.5);
      }

      // Fire colors: red → orange → yellow → white
      vec3 fireColor = mix(vec3(0.5, 0.0, 0.0), vec3(1.0, 0.3, 0.0), fire);
       fireColor = mix(fireColor, vec3(1.0, 0.8, 0.2), fire * fire);
       fireColor = mix(fireColor, vec3(1.0, 1.0, 0.8), fire * fire * fire * u_peak);

       // Soft saturation clamp: past the peak knee the white
       // mix blows out and buries subtle audio changes
       // (critique: over-saturation fatigues the eye).
       // Desaturate toward luminance instead of adding more white.
       float satKnee = smoothstep(0.6, 1.0, u_peak);
       float fireLum = dot(fireColor, vec3(0.299, 0.587, 0.114));
       fireColor = mix(fireColor, vec3(fireLum), satKnee * 0.45);

      // Embers rising — treble drives both the rise rate and a
      // per-ember sparkle twinkle, so hats/cymbals make the ash
      // scatter and glint
      float embers = 0.0;
      for (float i = 0.0; i < 15.0; i++) {
        float ex = hash(vec2(i, 0.0)) * 2.0 - 1.0;
        float ey = fract(hash(vec2(i, 1.0)) - t * 0.1 * (0.5 + hash(vec2(i, 2.0))) * (0.7 + u_treble * 0.6));
        float dist = length(vec2(p.x - ex * 0.5, p.y - ey * 2.0 + 0.5));
        float sparkle = 0.6 + 0.4 * sin(t * 20.0 + i * 3.1) * (0.5 + u_treble);
        embers += 0.003 / (dist + 0.01) * (0.5 + u_energy + u_treble * 0.9) * sparkle;
      }
      vec3 emberColor = vec3(1.0, 0.5, 0.1) * embers;

      // Crown glow at top
      float crown = exp(-abs(p.y - 0.7) * 5.0) * exp(-abs(p.x) * 2.0);
      vec3 crownColor = vec3(1.0, 0.8, 0.2) * crown * (0.5 + u_peak * 1.5);

      // Beat explosion — squared for a quantized snap
      float explosion = u_beat * u_beat * exp(-length(p) * 2.0) * 0.35;

      vec3 color = fireColor + emberColor + crownColor + vec3(1.0, 0.7, 0.3) * explosion;

      // Dark background with slight red tint
      color += vec3(0.05, 0.01, 0.0);

      // Shared grade: highlight rolloff + dither (see abstractWaves v4)
      ${outputGrade(1.2)}
      gl_FragColor = vec4(color, 1.0);
    }
  `,

  // ============================================================
  // WEST COAST SUNSET — "Borrowed Flame"
  // Smooth, laid-back, warm G-Funk atmosphere
  // ============================================================
  westCoastSunset: `
    precision highp float;
    uniform float u_time;
    uniform float u_bass;
    uniform float u_mid;
    uniform float u_treble;
    uniform float u_beat;
    uniform float u_energy;
    uniform float u_peak;
    uniform vec2 u_resolution;

    float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
    float noise(vec2 p) {
      vec2 i = floor(p); vec2 f = fract(p);
      f = f * f * (3.0 - 2.0 * f);
      return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
                 mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
    }

    void main() {
      vec2 uv = gl_FragCoord.xy / u_resolution.xy;
      vec2 p = uv * 2.0 - 1.0;
      p.x *= u_resolution.x / u_resolution.y;

      float t = u_time * 0.15;

      // Sunset gradient
      vec3 skyTop = vec3(0.1, 0.0, 0.2);
      vec3 skyMid = vec3(0.8, 0.2, 0.3);
      vec3 skyBot = vec3(1.0, 0.6, 0.1);
      vec3 sky = mix(skyBot, skyMid, smoothstep(-0.5, 0.2, p.y));
      sky = mix(sky, skyTop, smoothstep(0.2, 1.0, p.y));

      // Sun — transient peaks make it flare
      float sun = exp(-length(vec2(p.x, p.y - 0.3)) * (4.0 - u_bass * 2.0));
      vec3 sunColor = vec3(1.0, 0.7, 0.2) * sun * (0.85 + u_peak * 0.7);

      // Sun rays — rotation breathes with mids so the
      // rays are not a static starburst (critique: repetition)
      float rays = 0.0;
      for (float i = 0.0; i < 8.0; i++) {
        float angle = i * 0.785 + t * (0.1 + u_mid * 0.3);
        float ray = abs(sin(atan(p.y - 0.3, p.x) - angle));
        ray = 1.0 - smoothstep(0.0, 0.1, ray);
        ray *= exp(-length(vec2(p.x, p.y - 0.3)) * 1.5);
        rays += ray * 0.05 * (1.0 + u_energy);
      }

      // Palm tree silhouettes
      float palms = 0.0;
      for (float i = 0.0; i < 4.0; i++) {
        float px = -0.8 + i * 0.5 + hash(vec2(i, 0.0)) * 0.2;
        float trunk = (1.0 - smoothstep(0.0, 0.02, abs(p.x - px))) * smoothstep(-1.0, -0.2, p.y);
        palms += trunk * 0.8;
      }

      // Ocean reflection
      float ocean = smoothstep(-1.0, -0.3, p.y);
      vec3 oceanColor = mix(vec3(0.0, 0.1, 0.3), vec3(0.8, 0.4, 0.1), ocean) * (0.5 + u_mid * 0.3);

      // Smooth wave motion
      float waves = sin(p.x * 10.0 + t * 3.0) * 0.02 * ocean;

      // Beat pulse warmth — squared for a quantized snap
      float warmth = u_beat * u_beat * 0.12 * exp(-abs(p.y) * 2.0);

      vec3 color = sky + sunColor + vec3(1.0, 0.5, 0.2) * rays + oceanColor + waves + vec3(1.0, 0.3, 0.1) * warmth;

      // Palm silhouettes (darken)
      color = mix(color, vec3(0.0), palms);

      ${outputGrade(0.9)}
      gl_FragColor = vec4(color, 1.0);
    }
  `,

  // ============================================================
  // ABSTRACT WAVES — Default fallback (v4: perceptual color science)
  // v2 added: depth grid, secondary harmonic, peak particles, beat color shift
  // v3: highlight rolloff (no full-frame wash on loud sections), tighter glow
  // floor, slower palette evolution (~36 s), depth grid actually visible,
  // brighter peak particles.
  // v4: palette sweep in Oklch (no mid-sweep chroma dip, even hue velocity;
  // endpoints precomputed offline), +/-0.5 LSB hash dither after the tonemap
  // to kill 8-bit gradient banding.
  // Research: docs/knowledge-library/creative/shader-color-science-2026.md
  // ============================================================
  abstractWaves: `
    precision highp float;
    uniform float u_time;
    uniform float u_bass;
    uniform float u_mid;
    uniform float u_treble;
    uniform float u_beat;
    // Tempo-locked phase sawtooth (0..1), separate from the u_beat
    // impulse — used for the continuous palette drift below.
    uniform float u_beat_phase;
    uniform float u_energy;
    uniform float u_peak;
    uniform vec2 u_resolution;

    float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1,311.7)))*43758.5453); }

    // Oklch -> linear sRGB (Bjorn Ottosson matrices), shared snippet —
    // see the header comment. Used for the palette sweep: interpolating
    // in Oklch keeps chroma from dipping mid-sweep and hue velocity
    // even, where an RGB mix of these endpoints sags to 86% of
    // endpoint chroma at t=0.25 and decelerates through violet.
    // Endpoints are converted once, offline; the sweep itself is 3
    // lerps + this function.
    // See docs/knowledge-library/creative/shader-color-science-2026.md
    ${OKLCH_TO_LINEAR_SRGB}

    void main() {
      vec2 uv = gl_FragCoord.xy / u_resolution.xy;
      vec2 p = uv * 2.0 - 1.0;
      p.x *= u_resolution.x / u_resolution.y;

      float t = u_time * 0.5;

      // ── Primary layered wave interference (pumps with bass + beat) ──
      float wave = 0.0;
      for (float i = 1.0; i <= 5.0; i++) {
        float freq = 3.0 * i + u_mid * 2.0;
        // Slow breathing swell keeps the wave alive in quiet
        // sections (critique: stagnant when the music dips)
        float amp = (0.1 / i) * (0.85 + 0.15 * sin(t * 0.7 + i) + u_bass * 1.2 + u_beat * 1.2);
        float phase = t * (1.0 + i * 0.3) + p.x * freq;
        wave += sin(phase) * amp;
      }

      // ── Secondary harmonic (higher-freq, faint green — harmonic complexity cue) ──
      float harmonic = 0.0;
      for (float i = 6.0; i <= 8.0; i++) {
        float freq = 2.5 * i + u_treble * 3.0;
        float amp = (0.025 / i) * (1.0 + u_treble * 2.0 + u_mid * 0.8);
        harmonic += sin(t * (1.8 + i*0.2) + p.x * freq + 1.7) * amp;
      }

      float dist = abs(p.y - wave);
      float distH = abs(p.y - (wave*0.55 + harmonic));

      // Glow bands — width breathes with bass and punches on beats.
      // Floor raised (v3) so max bass+beat can't widen bands into a full-frame wash.
      float bands  = exp(-dist  * max(2.5, 7.0 - u_bass * 4.0 - u_beat * 1.5));
      float bandsH = exp(-distH * max(3.0, 9.0 - u_treble * 3.0)) * 0.55;

      // ── Depth grid behind waves (faint 3D cue — vision: "faint 3D grid") ──
      vec2 gridP = vec2(p.x * 1.2, p.y + 0.25) * 6.0;
      vec2 gp = fract(gridP) - 0.5;
      float gridLine = min(abs(gp.x), abs(gp.y));
      float grid = (1.0 - smoothstep(0.45, 0.48, gridLine)) * 0.3;
      grid *= (1.0 - smoothstep(0.0, 1.0, length(p))) * 0.5; // fade to center/edges
      grid *= (0.6 + u_mid * 0.6);
      float gridPersp = 1.0 / (abs(p.y + 0.45) + 0.25);
      grid *= clamp(gridPersp * 0.15, 0.0, 1.0);

      // ── Color: Oklch hue sweep at near-constant perceptual lightness (v4) ──
      // Endpoints precomputed offline from the v2 RGB palette:
      //   blue (0.2,0.4,1.0) -> oklch(0.7397, 0.1340, 262.03)
      //   pink (1.0,0.2,0.5) -> oklch(0.7544, 0.1735, 351.60)
      // Sweep verified numerically in-gamut at every step.
      vec3 okBlue = vec3(0.7397, 0.1340, 262.03);
      vec3 okPink = vec3(0.7544, 0.1735, 351.60);
      float sweep = sin(p.x * 2.0 + t*0.35) * 0.5 + 0.5;
      vec3 palette = oklch_to_linear_srgb(mix(okBlue, okPink, sweep));
      // Negative-side guard only: float32 validation (2026-09-23) found
      // worst_over = 0.03672, so values up to ~1.037 ride into the
      // exponential highlight rolloff below. Not strictly in-gamut.
      palette = max(palette, vec3(0.0));
      // Treble green hint + beat purple punch + bass warmth (RGB accents)
      vec3 color3 = vec3(0.0, 0.8, 0.6);
      palette = mix(palette, color3, u_treble * 0.35);
      // Purple accent: the phase sawtooth keeps a slow tempo-locked
      // drift (what u_beat used to supply before it became a pure
      // impulse); the beat impulse adds the on-grid punch.
      float beatMix = u_beat_phase * 0.15 + u_beat * 0.3;
      palette = mix(palette, vec3(0.7, 0.2, 1.0), beatMix);
      palette = mix(palette, vec3(1.0, 0.45, 0.15), u_bass * 0.15); // bass warmth

      // Peak-highlight: brighter where wave curvature peaks (vision: "brighter peaks when loud")
      float peakHl = (1.0 - smoothstep(0.0, 0.08, dist)) * (0.5 + u_peak * 0.9);

      // ── Peak particles: glowing dots along wave crest (vision: "dots along peaks") ──
      float particles = 0.0;
      for (float i = 0.0; i < 16.0; i++) {
        float px = fract(hash(vec2(i, 37.0)) * 43758.5) * 2.0 - 1.0;
        px *= u_resolution.x / u_resolution.y;
        // sample wave height at particle x — keeps dots glued to the wave
        float waveAtPx = 0.0;
        for (float k = 1.0; k <= 3.0; k++) {
          float fk = 3.0*k + u_mid*1.5;
          waveAtPx += sin(t*(1.0+k*0.3) + px*fk) * (0.1/k)*(1.0+u_bass*0.8);
        }
        float py = waveAtPx + fract(hash(vec2(i, 91.0)) - t*0.15*(0.4+hash(vec2(i,13.0))))*0.12 - 0.06;
        float d = length(vec2(p.x - px, (p.y - py)*1.6));
        float pSize = 0.008 + hash(vec2(i, 7.0))*0.006;
        particles += (pSize / (d + pSize)) * 0.045 * (1.0 + u_energy*1.2 + u_beat*1.5) * (0.7 + hash(vec2(i,19.0))*0.6);
      }

      // ── Background with subtle vignette ──
      vec3 bg = vec3(0.02, 0.02, 0.05);
      // Depth-grid contribution (cool, subtle)
      vec3 gridColor = vec3(0.15, 0.22, 0.45) * grid;
      // Harmonic line (green, faint)
      vec3 harmonicColor = vec3(0.15, 0.95, 0.45) * bandsH * (0.35 + u_treble*0.5);

      // Beat flash — focused center, warmer now
      float flash = u_beat * 0.55 * exp(-length(p) * 1.45);
      vec3 flashColor = mix(vec3(1.0, 0.9, 0.7), vec3(0.9, 0.4, 1.0), u_treble) * flash;

      // Subtle scan bloom at horizon
      float horizonBloom = exp(-abs(p.y - wave*0.2) * 12.0) * 0.04 * (1.0 + u_energy);

      vec3 color = bg + gridColor + palette * bands * (0.45 + u_energy * 1.35)
                 + harmonicColor + vec3(0.18, 0.4, 1.0) * horizonBloom
                 + palette * peakHl * 0.35
                 + vec3(0.9, 0.7, 1.0) * particles
                 + flashColor;

      // Energy vignette (stronger when loud)
      float vig = 1.0 - dot(p * 0.42, p * 0.42);
      color *= mix(1.0, vig, 0.22);

      // Shared grade (v3 rolloff + v4 dither, factored into
      // outputGrade): loud sections bloom instead of washing out to
      // flat white/pink; dither kills 8-bit banding.
      ${outputGrade(1.4)}
      gl_FragColor = vec4(color, 1.0);
    }
  `,

  // ============================================================
  // SPECTRAL REACTOR — "The Data Bridge"
  // Multi-band audio-reactive with feedback frame buffer.
  // Kick transient → geometry scale/vertex displacement.
  // Highs → chromatic aberration / glitch threshold.
  // Spectral centroid → hue rotation (dark bass = cold blues, bright vocals = reds/golds).
  // RMS → feedback-trail intensity.
  // ============================================================
  spectralReactor: `
    precision highp float;
    uniform float u_time;
    uniform float u_bass;
    uniform float u_mid;
    uniform float u_treble;
    uniform float u_beat;
    uniform float u_energy;
    uniform float u_peak;
    uniform float u_sub;
    uniform float u_high;
    uniform float u_transient;
    uniform float u_centroid;
    uniform float u_trail;
    uniform float u_key_hue;
    uniform float u_key_sat;
    uniform float u_key_conf;
    uniform float u_chroma_hue;
    uniform vec2 u_resolution;
    uniform sampler2D u_feedback_texture;

    float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1,311.7)))*43758.5453); }

    // Oklch -> linear sRGB, shared snippet (see file header).
    ${OKLCH_TO_LINEAR_SRGB}

    void main() {
      vec2 uv = gl_FragCoord.xy / u_resolution.xy;
      vec2 p = uv * 2.0 - 1.0;
      p.x *= u_resolution.x / u_resolution.y;

      float t = u_time * 0.4;

      // ── Feedback: sample previous frame with zoom/rotation ──
      vec4 feedback = texture2D(u_feedback_texture, uv);
      float trailIntensity = u_trail * 0.8;

      // ── Kick transient → geometry scale ──
      float kickScale = 1.0 + u_transient * 0.15 + u_sub * 0.1;
      vec2 kp = p / kickScale;

      // ── Highs → chromatic aberration / glitch ──
      float glitchThreshold = 0.7 - u_high * 0.4;
      float glitch = step(glitchThreshold, hash(vec2(floor(t * 8.0), floor(uv.y * 20.0))));
      float chromaOffset = glitch * 0.02 * u_high + u_transient * 0.01;

      // ── Spectral centroid → hue rotation, pulled toward the track's key ──
      // Dark bass (low centroid) = cold blues (~240°)
      // Bright vocals (high centroid) = reds/golds (~30°)
      // The detected key then biases that hue (docs/architecture/chroma-hue-mapping.md):
      // a confident key dominates, an ambiguous one barely moves the palette, and
      // the low-confidence neutral fallback leaves the centroid hue essentially intact.
      float centroidHue = mix(240.0, 30.0, u_centroid);
      float keyHue = u_key_hue * 360.0;
      // Weight by confidence: r=0.6+ takes over, r<0.4 contributes nothing.
      float keyWeight = smoothstep(0.4, 0.6, u_key_conf);
      float hueAngle = mix(centroidHue, keyHue, keyWeight);
      // Tier 2 chroma (chroma-hue-mapping.md): per-frame dominant pitch class
      // lets chord changes shift the grade within a track. -1 = inactive, so
      // pre-Tier-2 analyses render identically to before. Weight is modest —
      // the chord informs the palette, it does not replace the key blend.
      float chromaActive = step(0.0, u_chroma_hue);
      float chromaHueDeg = max(u_chroma_hue, 0.0) * 360.0;
      hueAngle = mix(hueAngle, chromaHueDeg, chromaActive * 0.45);
      float hueRad = radians(hueAngle);

      // ── Primary geometry: reactive tunnel ──
      float angle = atan(kp.y, kp.x);
      float radius = length(kp);

      // Tunnel depth pulses with bass; rotation breathes
      // with mids so the tunnel is not a constant spin
      // (critique: simple continuous rotation)
      float depth = radius * (2.0 + u_bass * 1.5) + t * (0.3 + u_mid * 0.5);

      // Spiral arms driven by mids
      float arms = 3.0 + floor(u_mid * 4.0);
      float spiral = sin(angle * arms + depth * 3.0 + t) * 0.5 + 0.5;

      // Grid pattern in polar space
      float gridR = fract(depth * 0.5) - 0.5;
      float gridA = fract(angle / 6.28318 * arms + t * 0.1) - 0.5;
      float grid = (1.0 - smoothstep(0.0, 0.05 + u_energy * 0.03, abs(gridR)))
                 * (1.0 - smoothstep(0.0, 0.03 + u_energy * 0.02, abs(gridA)));

      // ── Color from the key-influenced hue ──
      float L = 0.55 + u_energy * 0.2;
      // Chroma follows the key-derived saturation (major = brighter, minor =
      // moodier), nudged by the live bands so it still moves with the music.
      float C = (0.06 + u_key_sat * 0.12) + u_mid * 0.1 + u_transient * 0.08;
      vec3 baseColor = oklch_to_linear_srgb(vec3(L, C, hueAngle));

      // Beat flash — squared for a quantized snap
      float flash = u_beat * u_beat * 0.45 * exp(-radius * 2.0);

      // Transient peak highlight at the tunnel core
      float peakGlow = u_peak * 0.15 * exp(-radius * 1.5);

      // Compose scene
      vec3 scene = baseColor * grid * (0.4 + u_energy * 1.2);
      scene += baseColor * spiral * 0.15 * (0.5 + u_bass);
      scene += vec3(1.0, 0.9, 0.7) * flash;
      scene += vec3(1.0, 0.95, 0.85) * peakGlow;

      // Chromatic aberration: shift color channels
      if (chromaOffset > 0.001) {
        vec2 shift = vec2(chromaOffset, 0.0);
        float r = texture2D(u_feedback_texture, uv + shift).r;
        float b = texture2D(u_feedback_texture, uv - shift).b;
        scene = vec3(r, scene.g, b);
      }

      // ── Blend with feedback trail ──
      vec3 color = mix(scene, feedback.rgb, trailIntensity);

      // Vignette
      float vig = 1.0 - dot(p * 0.4, p * 0.4);
      color *= vig;

      // Shared grade: highlight rolloff + dither (see abstractWaves v4)
      ${outputGrade(1.3)}
      gl_FragColor = vec4(color, 1.0);
    }
  `,
} as const;

export type ShaderPresetName = keyof typeof SHADER_PRESETS;
