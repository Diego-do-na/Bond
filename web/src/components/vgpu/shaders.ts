/**
 * WGSL fragment shaders for Bond's live vgpu accents.
 *
 * Shaders are prepared lazily via `@vgpu/wgsl/prepare` only when WebGPU is
 * available, so browsers without WebGPU never load or parse WGSL.
 */
import type { ShaderSource } from "vgpu";

/**
 * Subtle Linear+Vercel lavender-blue & cyan drifting particle field.
 *
 * Uniform layout (all vec4f for strict 16-byte WGSL uniform alignment):
 * - motion:     x = elapsed time (s), y = speed multiplier, z = activity intensity (0..1), w = isLight (0|1)
 * - viewport:   x = width, y = height, z = variant (0 = backdrop, 1 = orb), w = unused
 * - tone_color: rgb = accent color (0..1), a = opacity scale
 */
export const AGENT_FIELD_WGSL = /* wgsl */ `
struct Params {
  motion: vec4f,
  viewport: vec4f,
  tone_color: vec4f,
}

@group(0) @binding(0) var<uniform> params: Params;

fn hash21(p: vec2f) -> f32 {
  var q = fract(p * vec2f(123.34, 456.21));
  q = q + dot(q, q + 45.32);
  return fract(q.x * q.y);
}

fn particleLayer(uv: vec2f, scale: f32, time: f32, speed: f32, seed: f32) -> f32 {
  let drift = vec2f(time * 0.045 * speed, -time * 0.032 * speed);
  let p = (uv + drift) * scale;
  let cell = floor(p);
  let local = fract(p) - 0.5;

  let h1 = hash21(cell + seed);
  let h2 = hash21(cell + seed + 19.7);

  // Sparse field: only ~38% of cells carry a visible particle
  if (h1 < 0.62) {
    return 0.0;
  }

  let offset = vec2f(
    sin(time * (0.6 + h1) + h2 * 6.2831) * 0.24,
    cos(time * (0.5 + h2) + h1 * 6.2831) * 0.24
  );
  let dist = length(local - offset);
  let radius = 0.055 + 0.045 * fract(h1 * 7.13);
  let dotAlpha = smoothstep(radius, radius * 0.15, dist);
  let twinkle = 0.55 + 0.45 * sin(time * (1.2 + h2 * 1.8) + h1 * 6.2831);
  return dotAlpha * twinkle;
}

@fragment fn fs_main(@location(0) uv: vec2f) -> @location(0) vec4f {
  let time = params.motion.x;
  let speed = params.motion.y;
  let intensity = params.motion.z;
  let isLight = params.motion.w;
  let w = max(params.viewport.x, 1.0);
  let h = max(params.viewport.y, 1.0);
  let isOrb = params.viewport.z > 0.5;

  let aspect = w / h;
  let centered = (uv - 0.5) * vec2f(aspect, 1.0);
  let radialDist = length(centered);

  var alpha = 0.0;
  var accent = params.tone_color.rgb;
  // Subtle Vercel cyan signal (#50e3c2) sheen on bright peaks
  let cyanSignal = select(vec3f(0.314, 0.890, 0.761), vec3f(0.055, 0.647, 0.643), isLight > 0.5);

  if (isOrb) {
    // Compact circular aura behind AgentPresence
    let normDist = length((uv - 0.5) * 2.0);
    let mask = smoothstep(1.0, 0.55, normDist);
    let ring = exp(-pow((normDist - 0.62) * 3.8, 2.0)) * (0.45 + 0.35 * sin(time * 2.4 * speed));
    let p1 = particleLayer(uv, 4.5, time, speed * 1.1, 3.1);
    let core = exp(-normDist * normDist * 2.4) * 0.38;
    accent = mix(accent, cyanSignal, clamp(ring * 0.28 + p1 * 0.18, 0.0, 0.32));
    alpha = (core + ring * 0.55 + p1 * 0.55) * mask * (0.55 + 0.45 * intensity);
  } else {
    // Full backdrop behind TeamMap: two subtle parallax particle layers + soft center glow
    let aspUv = vec2f(uv.x * aspect, uv.y);
    let farLayer = particleLayer(aspUv, 9.0, time, speed * 0.65, 1.7);
    let nearLayer = particleLayer(aspUv, 5.5, time, speed * 1.05, 11.3);

    // Subtle radial focus behind the Coordinator at center
    let centerGlow = exp(-radialDist * radialDist * 3.4) * (0.14 + 0.14 * intensity);
    let particles = (farLayer * 0.35 + nearLayer * 0.52) * (0.48 + 0.52 * intensity);
    let edgeFade = smoothstep(0.0, 0.08, uv.x) * smoothstep(1.0, 0.92, uv.x)
                 * smoothstep(0.0, 0.10, uv.y) * smoothstep(1.0, 0.90, uv.y);

    accent = mix(accent, cyanSignal, clamp(nearLayer * 0.25, 0.0, 0.28));
    alpha = (centerGlow + particles) * edgeFade;
  }

  // Light mode needs slightly gentler alpha to preserve AA contrast on pale glass
  let themeScale = select(1.0, 0.72, isLight > 0.5);
  let finalAlpha = clamp(alpha * params.tone_color.a * themeScale, 0.0, 0.65);

  // Premultiplied alpha output
  return vec4f(accent * finalAlpha, finalAlpha);
}
`;

/**
 * Diagonal privacy-redaction shimmer sweep.
 *
 * Uniform layout:
 * - motion:   x = elapsed time (s), y = active (0|1), z = isLight (0|1), w = unused
 * - viewport: x = width, y = height, z = unused, w = unused
 */
export const REDACTION_SHIMMER_WGSL = /* wgsl */ `
struct Params {
  motion: vec4f,
  viewport: vec4f,
}

@group(0) @binding(0) var<uniform> params: Params;

fn hash12(p: vec2f) -> f32 {
  var q = fract(vec3f(p.xyx) * 0.1031);
  q = q + dot(q, q.yzx + 33.33);
  return fract((q.x + q.y) * q.z);
}

@fragment fn fs_main(@location(0) uv: vec2f) -> @location(0) vec4f {
  let time = params.motion.x;
  let active = params.motion.y;
  let isLight = params.motion.z;

  // Linear+Vercel lavender-blue (#5e6ad2) + cyan signal (#50e3c2) privacy shimmer
  let darkBase = vec3f(0.369, 0.416, 0.824);
  let darkCyan = vec3f(0.314, 0.890, 0.761);
  let lightBase = vec3f(0.369, 0.416, 0.824);
  let lightCyan = vec3f(0.055, 0.647, 0.643);

  // Diagonal sweep band
  let diag = uv.x * 0.85 + uv.y * 0.35;
  let sweepPos = fract(time * 0.42) * 1.8 - 0.4;
  let band = exp(-pow((diag - sweepPos) * 5.2, 2.0));

  let baseCol = select(darkBase, lightBase, isLight > 0.5);
  let sweepCol = select(darkCyan, lightCyan, isLight > 0.5);
  let col = mix(baseCol, sweepCol, clamp(band * 0.45 * active, 0.0, 0.45));

  // Fine privacy bar micro-texture
  let cell = floor(vec2f(uv.x * max(params.viewport.x * 0.15, 8.0), uv.y * 4.0));
  let grain = hash12(cell + floor(time * 3.0) * 0.01) * 0.12;

  let baseAlpha = select(0.12, 0.08, isLight > 0.5);
  let sweepAlpha = band * select(0.30, 0.20, isLight > 0.5) * active;
  let finalAlpha = clamp(baseAlpha + sweepAlpha + grain * active * 0.5, 0.0, 0.48);

  return vec4f(col * finalAlpha, finalAlpha);
}
`;

let agentFieldCache: ShaderSource | null = null;
let redactionShimmerCache: ShaderSource | null = null;

/** Lazily compiles and caches the AgentField ShaderSource using @vgpu/wgsl/prepare. */
export async function getAgentFieldShader(): Promise<ShaderSource> {
  if (!agentFieldCache) {
    const { prepareShader } = await import("@vgpu/wgsl/prepare");
    agentFieldCache = prepareShader(AGENT_FIELD_WGSL, "bond-agent-field.wgsl");
  }
  return agentFieldCache;
}

/** Lazily compiles and caches the RedactionShimmer ShaderSource using @vgpu/wgsl/prepare. */
export async function getRedactionShimmerShader(): Promise<ShaderSource> {
  if (!redactionShimmerCache) {
    const { prepareShader } = await import("@vgpu/wgsl/prepare");
    redactionShimmerCache = prepareShader(REDACTION_SHIMMER_WGSL, "bond-redaction-shimmer.wgsl");
  }
  return redactionShimmerCache;
}
