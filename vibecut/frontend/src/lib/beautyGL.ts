/**
 * Beauty pass (Fases 1+2) — WebGL post-processing for the selected video clip.
 *
 * Original shader: edge-preserving bilateral skin smoothing limited by a
 * YCbCr skin-tone mask (further limited by a feathered face-oval mask when
 * face tracking data is available), soft highlight glow, unsharp sharpen,
 * brightness, contrast, warmth — plus landmark-driven reshape warps
 * (face slim, jaw, eye size, nose width, lip fullness, max ±8%) and
 * makeup blends (lip tint, blush, eye shadow).
 *
 * Same math family as the FFmpeg export chain in app/core/ffmpeg_render.py
 * for the phase-1 parameters, so preview and export match.
 *
 * All original work — no third-party assets or shader code.
 */

import type { FaceData } from './faceTrack'

export type BeautyParams = {
  retouch: number    // 0..100 skin smoothing
  glow: number       // 0..100 highlight lift
  sharpen: number    // 0..100 unsharp
  brightness: number // 0..100, 50 = neutral
  contrast: number   // 0..100, 50 = neutral
  warmth: number     // 0..100 cool→warm
  // fase 2 — rosto (0..100; remodelação limitada a ±8%)
  slim: number
  jaw: number
  eyeSize: number
  noseW: number
  lipFull: number
  // fase 2 — maquilhagem (0..100)
  lipTint: number
  blush: number
  shadow: number
}

export const BEAUTY_FACE_KEYS = ['slim', 'jaw', 'eyeSize', 'noseW', 'lipFull', 'lipTint', 'blush', 'shadow'] as const

export function beautyActive(p?: BeautyParams | null): boolean {
  if (!p) return false
  return !!(p.retouch || p.glow || p.sharpen ||
    (p.brightness && p.brightness !== 50) ||
    (p.contrast && p.contrast !== 50) || p.warmth ||
    p.slim || p.jaw || p.eyeSize || p.noseW || p.lipFull ||
    p.lipTint || p.blush || p.shadow)
}

const VERT = `
attribute vec2 aPos;
varying vec2 vUv;
void main() {
  vUv = vec2((aPos.x + 1.0) * 0.5, (1.0 - aPos.y) * 0.5);
  gl_Position = vec4(aPos, 0.0, 1.0);
}`

const FRAG = `
precision highp float;
uniform sampler2D uTex;
uniform vec2 uTexel;     // 1.0 / resolution
uniform float uAspect;   // width / height (distâncias em unidades de y)
uniform float uSmooth;   // 0..1
uniform float uGlow;     // 0..1
uniform float uSharpen;  // 0..1.4
uniform float uBright;   // -0.3..0.3
uniform float uContrast; // 0.7..1.3
uniform float uWarm;     // 0..1
// rostos (até 3)
uniform int uNumFaces;
uniform vec4 uOval[3];   // cx, cy, rx, ry (uv, unidades y para raios)
uniform float uAng[3];   // rotação do oval
uniform vec4 uWarp[3];   // slim, jaw, eyeSize, noseW (±1)
uniform vec4 uMk[3];     // lipTint, blush, shadow, lipFull
uniform vec2 uEyeL[3];
uniform vec2 uEyeR[3];
uniform vec2 uNoseP[3];
uniform vec2 uLipP[3];
uniform vec2 uCheekL[3];
uniform vec2 uCheekR[3];
uniform vec2 uJawP[3];
uniform float uFaceR[3]; // largura do rosto (unidades y)
varying vec2 vUv;

float dY(vec2 a, vec2 b) { vec2 d = a - b; d.x *= uAspect; return length(d); }

float skinMask(vec3 c) {
  float cb = -0.169*c.r - 0.331*c.g + 0.5*c.b + 0.5;
  float cr =  0.5*c.r - 0.419*c.g - 0.081*c.b + 0.5;
  return smoothstep(0.30,0.34,cb) * (1.0 - smoothstep(0.46,0.50,cb))
       * smoothstep(0.51,0.54,cr) * (1.0 - smoothstep(0.64,0.68,cr));
}

// máscara oval feathered por rosto (1 = dentro do rosto)
float ovalMask(vec2 uv, int f) {
  vec4 ov = uOval[f];
  vec2 p = uv - ov.xy;
  float ca = cos(-uAng[f]), sa = sin(-uAng[f]);
  p = vec2(p.x * ca - p.y * sa, p.x * sa + p.y * ca);
  float d = length(p / max(vec2(ov.z, ov.w), vec2(1e-4)));
  return 1.0 - smoothstep(0.80, 1.05, d);
}

// magnificar uma zona: amostra mais perto do centro (aumenta)
vec2 magnify(vec2 uv, vec2 c, float r, float amt) {
  if (amt <= 0.0) return uv;
  float d = dY(uv, c) / max(r, 1e-4);
  float fall = pow(max(0.0, 1.0 - d * d), 2.0);
  return c + (uv - c) / (1.0 + amt * fall);
}

// apertar horizontalmente à volta de um centro (afina)
vec2 squeezeX(vec2 uv, vec2 c, float r, float amt) {
  if (amt <= 0.0) return uv;
  vec2 d = uv - c; d.x *= uAspect;
  float fall = pow(max(0.0, 1.0 - pow(length(d) / max(r, 1e-4), 2.0)), 2.0);
  return vec2(c.x + (uv.x - c.x) * (1.0 + amt * fall), uv.y);
}

// afina o rosto inteiro (oval rodado)
vec2 slimWarp(vec2 uv, int f) {
  vec4 ov = uOval[f];
  float amt = -uWarp[f].x * 0.08;
  if (amt >= 0.0) return uv;
  vec2 p = uv - ov.xy;
  float ca = cos(-uAng[f]), sa = sin(-uAng[f]);
  vec2 lp = vec2(p.x * ca - p.y * sa, p.x * sa + p.y * ca);
  float d = length(lp / max(vec2(ov.z, ov.w), vec2(1e-4)));
  float fall = pow(max(0.0, 1.0 - d * d), 2.0);
  lp.x *= (1.0 + amt * fall);
  ca = cos(uAng[f]); sa = sin(uAng[f]);
  return ov.xy + vec2(lp.x * ca - lp.y * sa, lp.x * sa + lp.y * ca);
}

vec2 warpUV(vec2 uv) {
  for (int f = 0; f < 3; f++) {
    if (f >= uNumFaces) break;
    float fr = uFaceR[f];
    float es = uWarp[f].z * 0.10 * fr;
    uv = magnify(uv, uEyeL[f], 0.24 * fr, es);
    uv = magnify(uv, uEyeR[f], 0.24 * fr, es);
    uv = magnify(uv, uLipP[f], 0.30 * fr, uMk[f].w * 0.08 * fr);
    uv = squeezeX(uv, uNoseP[f], 0.32 * fr, -uWarp[f].w * 0.08 * fr);
    uv = squeezeX(uv, uJawP[f], 0.48 * fr, -uWarp[f].y * 0.08 * fr);
    uv = slimWarp(uv, f);
  }
  return uv;
}

// máscara elíptica genérica (rodada)
float ellipseMask(vec2 uv, vec2 c, float rx, float ry, float ang) {
  vec2 p = uv - c;
  float ca = cos(-ang), sa = sin(-ang);
  p = vec2(p.x * ca - p.y * sa, p.x * sa + p.y * ca);
  return 1.0 - smoothstep(0.85, 1.15, length(p / max(vec2(rx, ry), vec2(1e-4))));
}

vec3 makeup(vec3 col, vec2 uv) {
  for (int f = 0; f < 3; f++) {
    if (f >= uNumFaces) break;
    float fr = uFaceR[f];
    // lábios: tinte multiplicativo (soft-light aproximado)
    if (uMk[f].x > 0.0) {
      float m = ellipseMask(uv, uLipP[f], 0.30 * fr, 0.15 * fr, uAng[f]) * uMk[f].x;
      col = mix(col, col * vec3(1.45, 0.55, 0.75), m * 0.85);
    }
    // blush: adição suave nas maçãs do rosto
    if (uMk[f].y > 0.0) {
      float m = (ellipseMask(uv, uCheekL[f], 0.24 * fr, 0.18 * fr, uAng[f])
               + ellipseMask(uv, uCheekR[f], 0.24 * fr, 0.18 * fr, uAng[f])) * uMk[f].y;
      col += vec3(0.38, 0.10, 0.10) * min(m, 1.0) * 0.35;
    }
    // sombra nos olhos: escurecer suave acima dos olhos
    if (uMk[f].z > 0.0) {
      vec2 cL = uEyeL[f] + vec2(0.0, -0.10 * fr);
      vec2 cR = uEyeR[f] + vec2(0.0, -0.10 * fr);
      float m = (ellipseMask(uv, cL, 0.22 * fr, 0.11 * fr, uAng[f])
               + ellipseMask(uv, cR, 0.22 * fr, 0.11 * fr, uAng[f])) * uMk[f].z;
      col = mix(col, col * vec3(0.68, 0.63, 0.70), min(m, 1.0) * 0.8);
    }
  }
  return col;
}

void main() {
  vec2 wuv = warpUV(vUv);
  vec3 c = texture2D(uTex, wuv).rgb;
  vec3 sum = vec3(0.0);
  float wsum = 0.0;
  // bilateral blur: smooths skin, keeps edges
  for (int x = -3; x <= 3; x++) {
    for (int y = -3; y <= 3; y++) {
      vec3 t = texture2D(uTex, wuv + vec2(float(x), float(y)) * uTexel * 1.5).rgb;
      vec3 d = t - c;
      float w = exp(-float(x*x + y*y) / 8.0) * exp(-dot(d, d) / 0.02);
      sum += t * w;
      wsum += w;
    }
  }
  vec3 smoothed = sum / wsum;
  // máscara: tom de pele × oval do rosto (quando há rostos detetados)
  float mask = uSmooth * skinMask(c);
  if (uNumFaces > 0) {
    float om = 0.0;
    for (int f = 0; f < 3; f++) { if (f < uNumFaces) om = max(om, ovalMask(wuv, f)); }
    mask *= om;
  }
  vec3 outC = mix(c, smoothed, mask);
  float l = dot(outC, vec3(0.299, 0.587, 0.114));
  outC += uGlow * smoothstep(0.5, 1.0, l) * 0.25;
  outC.r += uWarm * 0.10;
  outC.b -= uWarm * 0.10;
  outC = (outC - 0.5) * uContrast + 0.5 + uBright;
  // sharpen: unsharp 4-vizinhos
  vec3 nb = texture2D(uTex, wuv + vec2(uTexel.x, 0.0)).rgb
          + texture2D(uTex, wuv - vec2(uTexel.x, 0.0)).rgb
          + texture2D(uTex, wuv + vec2(0.0, uTexel.y)).rgb
          + texture2D(uTex, wuv - vec2(0.0, uTexel.y)).rgb;
  outC += uSharpen * (4.0 * c - nb) * 0.25;
  outC = makeup(outC, vUv);
  gl_FragColor = vec4(clamp(outC, 0.0, 1.0), 1.0);
}`

type GLState = {
  cv: HTMLCanvasElement
  gl: WebGLRenderingContext
  prog: WebGLProgram
  loc: Record<string, WebGLUniformLocation | null>
  buf: WebGLBuffer
  tex: WebGLTexture
  ok: boolean
}

let st: GLState | null = null

function init(): GLState | null {
  if (st) return st.ok ? st : null
  try {
    const cv = document.createElement('canvas')
    const gl = cv.getContext('webgl', { preserveDrawingBuffer: true, antialias: false }) as WebGLRenderingContext | null
    if (!gl) return null
    const sh = (type: number, src: string) => {
      const s = gl.createShader(type)!
      gl.shaderSource(s, src)
      gl.compileShader(s)
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s) || 'shader')
      return s
    }
    const prog = gl.createProgram()!
    gl.attachShader(prog, sh(gl.VERTEX_SHADER, VERT))
    gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FRAG))
    gl.linkProgram(prog)
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog) || 'link')
    gl.useProgram(prog)
    const buf = gl.createBuffer()!
    gl.bindBuffer(gl.ARRAY_BUFFER, buf)
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW)
    const aPos = gl.getAttribLocation(prog, 'aPos')
    gl.enableVertexAttribArray(aPos)
    gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0)
    const names = ['uTex', 'uTexel', 'uAspect', 'uSmooth', 'uGlow', 'uSharpen', 'uBright', 'uContrast', 'uWarm',
      'uNumFaces', 'uOval', 'uAng', 'uWarp', 'uMk', 'uEyeL', 'uEyeR', 'uNoseP', 'uLipP', 'uCheekL', 'uCheekR', 'uJawP', 'uFaceR']
    const loc: Record<string, WebGLUniformLocation | null> = {}
    for (const n of names) loc[n] = gl.getUniformLocation(prog, n)
    const tex = gl.createTexture()!
    gl.bindTexture(gl.TEXTURE_2D, tex)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR)
    st = { cv, gl, prog, loc, buf, tex, ok: true }
    return st
  } catch {
    st = { cv: null as any, gl: null as any, prog: null as any, loc: {}, buf: null as any, tex: null as any, ok: false }
    return null
  }
}

const MAX_FACES = 3

/** Processa um frame (canvas 2D com o clip já enquadrado) e devolve o canvas WebGL pronto para drawImage. */
export function beautyProcess(src: HTMLCanvasElement, p: BeautyParams, faces?: FaceData[] | null): HTMLCanvasElement | null {
  const s = init()
  if (!s) return null
  const { gl, cv, loc } = s
  const W = src.width, H = src.height
  if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H }
  gl.viewport(0, 0, W, H)
  gl.useProgram(s.prog)
  const aPos = gl.getAttribLocation(s.prog, 'aPos')
  gl.bindBuffer(gl.ARRAY_BUFFER, s.buf)
  gl.enableVertexAttribArray(aPos)
  gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0)
  gl.activeTexture(gl.TEXTURE0)
  gl.bindTexture(gl.TEXTURE_2D, s.tex)
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, src)
  gl.uniform1i(loc.uTex!, 0)
  gl.uniform2f(loc.uTexel!, 1 / W, 1 / H)
  gl.uniform1f(loc.uAspect!, W / H)
  gl.uniform1f(loc.uSmooth!, Math.min(100, Math.max(0, p.retouch)) / 100)
  gl.uniform1f(loc.uGlow!, Math.min(100, Math.max(0, p.glow)) / 100)
  gl.uniform1f(loc.uSharpen!, (Math.min(100, Math.max(0, p.sharpen)) / 100) * 1.4)
  gl.uniform1f(loc.uBright!, ((p.brightness - 50) / 100) * 0.6)
  gl.uniform1f(loc.uContrast!, 1 + ((p.contrast - 50) / 100) * 0.6)
  gl.uniform1f(loc.uWarm!, Math.min(100, Math.max(0, p.warmth)) / 100)

  const fs = (faces || []).slice(0, MAX_FACES)
  gl.uniform1i(loc.uNumFaces!, fs.length)
  if (fs.length) {
    const oval = new Float32Array(MAX_FACES * 4)
    const ang = new Float32Array(MAX_FACES)
    const warp = new Float32Array(MAX_FACES * 4)
    const mk = new Float32Array(MAX_FACES * 4)
    const pts: Record<string, Float32Array> = {
      uEyeL: new Float32Array(MAX_FACES * 2), uEyeR: new Float32Array(MAX_FACES * 2),
      uNoseP: new Float32Array(MAX_FACES * 2), uLipP: new Float32Array(MAX_FACES * 2),
      uCheekL: new Float32Array(MAX_FACES * 2), uCheekR: new Float32Array(MAX_FACES * 2),
      uJawP: new Float32Array(MAX_FACES * 2),
    }
    const fr = new Float32Array(MAX_FACES)
    const clamp01 = (v: number) => Math.min(1, Math.max(0, v))
    fs.forEach((f, i) => {
      oval.set([f.oval.cx, f.oval.cy, f.oval.rx, f.oval.ry], i * 4)
      ang[i] = f.oval.ang
      warp.set([p.slim / 100, p.jaw / 100, p.eyeSize / 100, p.noseW / 100], i * 4)
      mk.set([clamp01(p.lipTint / 100), clamp01(p.blush / 100), clamp01(p.shadow / 100), clamp01(p.lipFull / 100)], i * 4)
      pts.uEyeL.set([f.eyeL.x, f.eyeL.y], i * 2)
      pts.uEyeR.set([f.eyeR.x, f.eyeR.y], i * 2)
      pts.uNoseP.set([f.nose.x, f.nose.y], i * 2)
      pts.uLipP.set([f.lip.x, f.lip.y], i * 2)
      pts.uCheekL.set([f.cheekL.x, f.cheekL.y], i * 2)
      pts.uCheekR.set([f.cheekR.x, f.cheekR.y], i * 2)
      pts.uJawP.set([f.jaw.x, f.jaw.y], i * 2)
      fr[i] = f.faceR
    })
    gl.uniform4fv(loc.uOval!, oval)
    gl.uniform1fv(loc.uAng!, ang)
    gl.uniform4fv(loc.uWarp!, warp)
    gl.uniform4fv(loc.uMk!, mk)
    gl.uniform2fv(loc.uEyeL!, pts.uEyeL)
    gl.uniform2fv(loc.uEyeR!, pts.uEyeR)
    gl.uniform2fv(loc.uNoseP!, pts.uNoseP)
    gl.uniform2fv(loc.uLipP!, pts.uLipP)
    gl.uniform2fv(loc.uCheekL!, pts.uCheekL)
    gl.uniform2fv(loc.uCheekR!, pts.uCheekR)
    gl.uniform2fv(loc.uJawP!, pts.uJawP)
    gl.uniform1fv(loc.uFaceR!, fr)
  }
  gl.drawArrays(gl.TRIANGLES, 0, 3)
  return cv
}
