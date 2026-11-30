/**
 * Beauty pass (Fase 1) — WebGL post-processing for the selected video clip.
 *
 * Original shader: edge-preserving bilateral skin smoothing limited by a
 * YCbCr skin-tone mask, plus soft highlight glow, sharpen, brightness,
 * contrast and warmth. Same math family as the FFmpeg export chain in
 * app/core/ffmpeg_render.py so preview and export match.
 *
 * All original work — no third-party assets or code.
 */

export type BeautyParams = {
  retouch: number    // 0..100 skin smoothing
  glow: number       // 0..100 highlight lift
  sharpen: number    // 0..100 unsharp
  brightness: number // 0..100, 50 = neutral
  contrast: number   // 0..100, 50 = neutral
  warmth: number     // 0..100 cool→warm
}

export function beautyActive(p?: BeautyParams | null): boolean {
  if (!p) return false
  return !!(p.retouch || p.glow || p.sharpen ||
    (p.brightness && p.brightness !== 50) ||
    (p.contrast && p.contrast !== 50) || p.warmth)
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
uniform float uSmooth;   // 0..1
uniform float uGlow;     // 0..1
uniform float uSharpen;  // 0..1.4
uniform float uBright;   // -0.3..0.3
uniform float uContrast; // 0.7..1.3
uniform float uWarm;     // 0..1
varying vec2 vUv;

float skinMask(vec3 c) {
  float cb = -0.169*c.r - 0.331*c.g + 0.5*c.b + 0.5;
  float cr =  0.5*c.r - 0.419*c.g - 0.081*c.b + 0.5;
  return smoothstep(0.30,0.34,cb) * (1.0 - smoothstep(0.46,0.50,cb))
       * smoothstep(0.51,0.54,cr) * (1.0 - smoothstep(0.64,0.68,cr));
}

void main() {
  vec3 c = texture2D(uTex, vUv).rgb;
  vec3 sum = vec3(0.0);
  float wsum = 0.0;
  // bilateral blur: smooths skin, keeps edges
  for (int x = -3; x <= 3; x++) {
    for (int y = -3; y <= 3; y++) {
      vec3 t = texture2D(uTex, vUv + vec2(float(x), float(y)) * uTexel * 1.5).rgb;
      vec3 d = t - c;
      float w = exp(-float(x*x + y*y) / 8.0) * exp(-dot(d, d) / 0.02);
      sum += t * w;
      wsum += w;
    }
  }
  vec3 smoothed = sum / wsum;
  vec3 outC = mix(c, smoothed, uSmooth * skinMask(c));
  float l = dot(outC, vec3(0.299, 0.587, 0.114));
  outC += uGlow * smoothstep(0.5, 1.0, l) * 0.25;
  // warmth: shift red/blue apart (cool→warm)
  outC.r += uWarm * 0.10;
  outC.b -= uWarm * 0.10;
  // brightness/contrast around mid gray (same family as FFmpeg eq)
  outC = (outC - 0.5) * uContrast + 0.5 + uBright;
  // sharpen: 4-neighbour unsharp mask
  vec3 nb = texture2D(uTex, vUv + vec2(uTexel.x, 0.0)).rgb
          + texture2D(uTex, vUv - vec2(uTexel.x, 0.0)).rgb
          + texture2D(uTex, vUv + vec2(0.0, uTexel.y)).rgb
          + texture2D(uTex, vUv - vec2(0.0, uTexel.y)).rgb;
  outC += uSharpen * (4.0 * c - nb) * 0.25;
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
    const names = ['uTex', 'uTexel', 'uSmooth', 'uGlow', 'uSharpen', 'uBright', 'uContrast', 'uWarm']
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

/** Processa um frame (canvas 2D com o clip já enquadrado) e devolve o canvas WebGL pronto para drawImage. */
export function beautyProcess(src: HTMLCanvasElement, p: BeautyParams): HTMLCanvasElement | null {
  const s = init()
  if (!s) return null
  const { gl, cv } = s
  const W = src.width, H = src.height
  if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H }
  gl.viewport(0, 0, W, H)
  gl.useProgram(s.prog)
  gl.bindBuffer(gl.ARRAY_BUFFER, s.buf)
  const aPos = gl.getAttribLocation(s.prog, 'aPos')
  gl.enableVertexAttribArray(aPos)
  gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0)
  gl.activeTexture(gl.TEXTURE0)
  gl.bindTexture(gl.TEXTURE_2D, s.tex)
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, src)
  gl.uniform1i(s.loc.uTex!, 0)
  gl.uniform2f(s.loc.uTexel!, 1 / W, 1 / H)
  gl.uniform1f(s.loc.uSmooth!, Math.min(100, Math.max(0, p.retouch)) / 100)
  gl.uniform1f(s.loc.uGlow!, Math.min(100, Math.max(0, p.glow)) / 100)
  gl.uniform1f(s.loc.uSharpen!, (Math.min(100, Math.max(0, p.sharpen)) / 100) * 1.4)
  gl.uniform1f(s.loc.uBright!, ((p.brightness - 50) / 100) * 0.6)
  gl.uniform1f(s.loc.uContrast!, 1 + ((p.contrast - 50) / 100) * 0.6)
  gl.uniform1f(s.loc.uWarm!, Math.min(100, Math.max(0, p.warmth)) / 100)
  gl.drawArrays(gl.TRIANGLES, 0, 3)
  return cv
}
