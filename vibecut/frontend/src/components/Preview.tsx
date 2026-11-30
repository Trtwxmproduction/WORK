import { useEffect, useRef } from 'react'
import { useStore } from '../store'
import { ASPECT_SIZES, timelineDuration, videoLayout, transDur, VClip, TClip, AClip, OClip, Chroma, Beauty } from '../types'
import { beautyActive, beautyProcess } from '../lib/beautyGL'
import { detectFaces } from '../lib/faceTrack'

/** Presets de filtro — partilhados entre preview e exportação (ver backend eq). */
export const FILTER_PRESETS: Record<string, { label: string; p: Record<string, number> }> = {
  nenhum: { label: 'Original', p: {} },
  cinema: { label: '🎬 Cinema', p: { brightness: 0.02, contrast: 1.14, saturation: 0.92, hue: 0 } },
  teal: { label: '🎬 Teal & Orange', p: { brightness: 0.02, contrast: 1.12, saturation: 1.08, hue: 8 } },
  vintage: { label: '🎞 Vintage', p: { brightness: 0.05, contrast: 0.92, saturation: 0.75, hue: -6, sepia: 0.25 } },
  pb: { label: '⬛ Preto & Branco', p: { saturation: 0, contrast: 1.1 } },
  vivid: { label: '✨ Vívido', p: { contrast: 1.2, saturation: 1.35 } },
  frio: { label: '❄ Frio', p: { hue: -12, saturation: 1.05, brightness: 0.02 } },
  quente: { label: '🔥 Quente', p: { hue: 10, saturation: 1.12, brightness: 0.03 } },
  desbotado: { label: '🌫 Desbotado', p: { contrast: 0.85, saturation: 0.8, brightness: 0.08 } },
  noir: { label: '🎬 Noir', p: { saturation: 0, contrast: 1.35, brightness: -0.03 } },
  // ---- moda & beleza (tons de pele preservados) ----
  glam: { label: '💫 Soft Glam', p: { brightness: 0.04, contrast: 1.05, saturation: 1.08, sepia: 0.06 } },
  beleza: { label: '🧖 Beleza (pele suave)', p: { brightness: 0.05, contrast: 0.97, saturation: 1.04 } },
  editorial: { label: '📸 Editorial Moda', p: { brightness: 0.0, contrast: 1.22, saturation: 0.92, hue: -4 } },
  golden: { label: '🌅 Golden Hour', p: { brightness: 0.05, contrast: 1.08, saturation: 1.15, hue: 10, sepia: 0.12 } },
  bronze: { label: '🥇 Bronze Glow', p: { brightness: 0.03, contrast: 1.1, saturation: 1.18, hue: 6 } },
  rose: { label: '🌹 Rosé', p: { brightness: 0.04, contrast: 1.02, saturation: 1.12, hue: -6 } },
}

export function filterString(p: Record<string, number>): string {
  const parts: string[] = []
  // brightness no projeto é ADITIVO (igual ao eq=brightness do FFmpeg);
  // o filtro CSS brightness() é multiplicativo → converter 1+valor
  if (p.brightness) parts.push(`brightness(${1 + p.brightness})`)
  if (p.contrast && p.contrast !== 1) parts.push(`contrast(${p.contrast})`)
  if (p.saturation !== undefined && p.saturation !== 1) parts.push(`saturate(${p.saturation})`)
  if (p.hue) parts.push(`hue-rotate(${p.hue}deg)`)
  if (p.sepia) parts.push(`sepia(${p.sepia})`)
  if (p.vDenoise && p.vDenoise > 0.01) parts.push(`blur(${(p.vDenoise * 3).toFixed(1)}px)`)
  return parts.join(' ') || 'none'
}

// ---------------------------------------------------------------------------
// Cor pro — curvas (spline natural, igual ao FFmpeg curves) + temperatura/tinte
// + balanço de brancos gray-world. Mesmos parâmetros do backend (ffmpeg_render).
// ---------------------------------------------------------------------------
export const CURVE_PRESETS: Record<string, [number, number][]> = {
  curvaS: [[0, 0], [0.25, 0.18], [0.5, 0.5], [0.75, 0.82], [1, 1]],
  fade: [[0, 0.08], [0.5, 0.52], [1, 0.92]],
  contraste: [[0, 0], [0.45, 0.38], [0.55, 0.62], [1, 1]],
  sombraLift: [[0, 0.07], [0.3, 0.32], [1, 1]],
  // LOG → Rec.709: recupera pretos e contraste de filmagens em log (cor real)
  log: [[0, 0], [0.09, 0.01], [0.35, 0.3], [0.65, 0.72], [1, 1]],
}

/** Pontos da curva (preset + sliders sombras/meios/realces) — igual ao _curve_points do backend. */
function curvePoints(fl: Record<string, number>): [number, number][] | null {
  let pts: [number, number][] | null = null
  const cp = fl.curve
  if (cp && CURVE_PRESETS[cp]) pts = CURVE_PRESETS[cp].map((p) => [p[0], p[1]] as [number, number])
  const manual: [number, number][] = []
  for (const [key, xx, amp] of [['shadows', 0.25, 0.12], ['mids', 0.5, 0.1], ['highlights', 0.75, 0.12]] as const) {
    const v = fl[key] || 0
    if (Math.abs(v) > 0.5) manual.push([xx, Math.min(1, Math.max(0, xx + (v / 100) * amp))])
  }
  if (manual.length) {
    const merged = new Map<number, number>((pts || [[0, 0], [1, 1]]).map((p) => [p[0], p[1]]))
    for (const [x, y] of manual) merged.set(x, y)
    pts = [...merged.entries()].sort((a, b) => a[0] - b[0]) as [number, number][]
  }
  return pts
}

/** Spline natural cúbica (a mesma interpolação do filtro curves do FFmpeg). */
function splineEval(pts: [number, number][], xs: number[]): number[] {
  const n = pts.length
  const ys = pts.map((p) => p[1])
  if (n === 1) return xs.map(() => ys[0])
  // segundas derivadas (sistema tridiagonal — algoritmo de Thomas)
  const m = new Array<number>(n).fill(0)
  const l = new Array<number>(n).fill(0)
  for (let i = 1; i < n - 1; i++) {
    const dx1 = pts[i][0] - pts[i - 1][0], dx2 = pts[i + 1][0] - pts[i][0]
    const r = (ys[i + 1] - ys[i]) / dx2 - (ys[i] - ys[i - 1]) / dx1
    const den = dx1 * m[i - 1] + 2 * (dx1 + dx2)
    m[i] = -dx2 / den
    l[i] = (r - dx1 * l[i - 1]) / den
  }
  for (let i = n - 2; i >= 1; i--) m[i] = m[i] * m[i + 1] + l[i]
  return xs.map((x) => {
    if (x <= pts[0][0]) return ys[0]
    if (x >= pts[n - 1][0]) return ys[n - 1]
    let i = 0
    while (i < n - 2 && x > pts[i + 1][0]) i++
    const dx1 = pts[i + 1][0] - pts[i][0]
    const A = (pts[i + 1][0] - x) / dx1, B = (x - pts[i][0]) / dx1
    return (A * ys[i] + B * ys[i + 1] +
      ((m[i] * (A ** 3 - A) + m[i + 1] * (B ** 3 - B)) * dx1 * dx1) / 6)
  })
}

let gradeLUT: { key: string; r: Uint8ClampedArray; g: Uint8ClampedArray; b: Uint8ClampedArray } | null = null

function buildGradeLUT(fl: Record<string, number>) {
  const pts = curvePoints(fl)
  const xs = Array.from({ length: 256 }, (_, i) => i / 255)
  let base: number[]
  if (pts) base = splineEval([[0, 0], ...pts.filter((p) => p[0] > 0 && p[0] < 1), [1, 1]] as [number, number][], xs)
  else base = xs.slice()
  const temp = (fl.temperature || 0) / 100  // -1..1 → ganhos por canal
  const tint = (fl.tint || 0) / 100
  const rGain = 1 + temp * 0.12 + tint * 0.05
  const gGain = 1 - tint * 0.1
  const bGain = 1 - temp * 0.12 - tint * 0.05
  const r = new Uint8ClampedArray(256), g = new Uint8ClampedArray(256), b = new Uint8ClampedArray(256)
  for (let i = 0; i < 256; i++) {
    r[i] = Math.round(Math.max(0, Math.min(255, base[i] * 255 * rGain)))
    g[i] = Math.round(Math.max(0, Math.min(255, base[i] * 255 * gGain)))
    b[i] = Math.round(Math.max(0, Math.min(255, base[i] * 255 * bGain)))
  }
  gradeLUT = { key: JSON.stringify(fl), r, g, b }
}

export function needsGrade(fl: Record<string, number> | undefined): boolean {
  if (!fl) return false
  return !!(fl.curve || fl.shadows || fl.mids || fl.highlights ||
    fl.temperature || fl.tint || fl.autoWB)
}

const gradeCv = typeof document !== 'undefined' ? document.createElement('canvas') : null
const wbCv = typeof document !== 'undefined' ? document.createElement('canvas') : null

/** Cor pro na preview: LUT por canal (curvas/temperatura/tinte) + gray-world autoWB. */
export function applyGrade(ctx: CanvasRenderingContext2D, W: number, H: number, fl: Record<string, number>) {
  if (!gradeCv || !needsGrade(fl)) return
  const key = JSON.stringify(fl)
  if (!gradeLUT || gradeLUT.key !== key) buildGradeLUT(fl)
  const lut = gradeLUT!
  const img = ctx.getImageData(0, 0, W, H)
  const d = img.data
  let rG = 1, gG = 1, bG = 1
  if (fl.autoWB) {
    // gray-world aproximado: médias dos canais numa amostra 64x64 do frame
    wbCv!.width = 64; wbCv!.height = 64
    const wc = wbCv!.getContext('2d')!
    wc.drawImage(ctx.canvas, 0, 0, 64, 64)
    const wd = wc.getImageData(0, 0, 64, 64).data
    let mr = 0, mg = 0, mb = 0
    for (let i = 0; i < wd.length; i += 4) { mr += wd[i]; mg += wd[i + 1]; mb += wd[i + 2] }
    const n = wd.length / 4
    mr /= n; mg /= n; mb /= n
    const mean = (mr + mg + mb) / 3
    rG = Math.min(1.3, Math.max(0.75, mean / (mr || 1)))
    gG = Math.min(1.3, Math.max(0.75, mean / (mg || 1)))
    bG = Math.min(1.3, Math.max(0.75, mean / (mb || 1)))
  }
  for (let i = 0; i < d.length; i += 4) {
    d[i] = lut.r[d[i]] * rG
    d[i + 1] = lut.g[d[i + 1]] * gG
    d[i + 2] = lut.b[d[i + 2]] * bG
  }
  ctx.putImageData(img, 0, 0)
}

/** Desenha o clip num canvas intermédio, aplica o grade e compõe no principal. */
type DrawSrc = CanvasImageSource & { width?: number; height?: number; naturalWidth?: number; naturalHeight?: number; videoWidth?: number; videoHeight?: number }
function drawGraded(ctx: CanvasRenderingContext2D, src: DrawSrc, W: number, H: number,
                    fit: 'cover' | 'contain', scale: number, dx: number, dy: number,
                    fl: Record<string, number>) {
  if (!gradeCv) return
  gradeCv.width = W; gradeCv.height = H
  const g = gradeCv.getContext('2d')!
  g.clearRect(0, 0, W, H)
  drawCover(g, src, W, H, fit, scale, dx, dy)
  applyGrade(g, W, H, fl)
  ctx.drawImage(gradeCv, 0, 0)
}

type ElMap = Map<string, HTMLVideoElement | HTMLAudioElement>

/** Beleza (fases 1+2): passa o frame já enquadrado pelo WebGL (pele/glow/cor/rosto) e devolve o canvas processado. */
function beautyFrame(src: DrawSrc, W: number, H: number,
                     fit: 'cover' | 'contain', scale: number, dx: number, dy: number,
                     bt: Beauty, videoEl?: HTMLVideoElement): HTMLCanvasElement | null {
  if (!gradeCv || !beautyActive(bt)) return null
  gradeCv.width = W; gradeCv.height = H
  const g = gradeCv.getContext('2d')!
  g.clearRect(0, 0, W, H)
  drawCover(g, src, W, H, fit, scale, dx, dy)
  const faces = videoEl && (bt.slim || bt.jaw || bt.eyeSize || bt.noseW || bt.lipFull || bt.retouch)
    ? detectFaces(videoEl) : undefined
  return beautyProcess(gradeCv, bt, faces)
}

/** Retoque de pele na preview: blur da zona oval misturado por cima do frame.
 *  Mesma matemática do export (maskedmerge com máscara feathered). */
const retouchCv = typeof document !== 'undefined' ? document.createElement('canvas') : null
function applyRetouch(ctx: CanvasRenderingContext2D, W: number, H: number,
                      rt: { strength: number; x: number; y: number; r: number }) {
  if (!retouchCv || !rt || rt.strength <= 0) return
  retouchCv.width = W; retouchCv.height = H
  const rc = retouchCv.getContext('2d')!
  rc.clearRect(0, 0, W, H)
  rc.filter = `blur(${Math.max(2, Math.round(6 * H / 720))}px)`
  rc.drawImage(ctx.canvas, 0, 0)
  rc.filter = 'none'
  const cx = rt.x * W, cy = rt.y * H, R = Math.max(4, rt.r * H)
  const g = rc.createRadialGradient(cx, cy, Math.max(0, R * 0.45), cx, cy, R)
  g.addColorStop(0, 'rgba(255,255,255,1)')
  g.addColorStop(1, 'rgba(255,255,255,0)')
  rc.globalCompositeOperation = 'destination-in'
  rc.fillStyle = g
  rc.fillRect(0, 0, W, H)
  rc.globalCompositeOperation = 'source-over'
  ctx.save()
  ctx.globalAlpha = Math.min(1, Math.max(0, rt.strength))
  ctx.drawImage(retouchCv, 0, 0)
  ctx.restore()
}

/** Nitidez na preview: unsharp mask 3×3 (kernel com base na vizinhança cruz). */
function applySharpen(ctx: CanvasRenderingContext2D, W: number, H: number, amount: number) {
  const k = (Math.min(100, Math.max(0, amount)) / 100) * 1.4
  if (k <= 0.01) return
  const img = ctx.getImageData(0, 0, W, H)
  const d = img.data
  const src = new Uint8ClampedArray(d)
  for (let y = 1; y < H - 1; y++) {
    let i = (y * W + 1) * 4
    for (let x = 1; x < W - 1; x++, i += 4) {
      for (let ch = 0; ch < 3; ch++) {
        const c0 = src[i + ch]
        const lap = 4 * c0 - src[i - 4 + ch] - src[i + 4 + ch]
          - src[i - W * 4 + ch] - src[i + W * 4 + ch]
        d[i + ch] = c0 + k * lap * 0.5
      }
    }
  }
  ctx.putImageData(img, 0, 0)
}

/** Grão de filme na preview: ruído animado em composite 'overlay'. */
let noiseTile: HTMLCanvasElement | null = null
function getNoiseTile(): HTMLCanvasElement {
  if (noiseTile) return noiseTile
  const t = document.createElement('canvas')
  t.width = t.height = 128
  const tc = t.getContext('2d')!
  const img = tc.createImageData(128, 128)
  for (let i = 0; i < img.data.length; i += 4) {
    const v = 128 + (Math.random() * 2 - 1) * 64
    img.data[i] = img.data[i + 1] = img.data[i + 2] = v
    img.data[i + 3] = 255
  }
  tc.putImageData(img, 0, 0)
  noiseTile = t
  return t
}
function applyGrain(ctx: CanvasRenderingContext2D, W: number, H: number, amount: number) {
  const a = (Math.min(100, Math.max(0, amount)) / 100) * 0.32
  if (a <= 0.01) return
  const pat = ctx.createPattern(getNoiseTile(), 'repeat')
  if (!pat) return
  ctx.save()
  ctx.globalAlpha = a
  ctx.globalCompositeOperation = 'overlay'
  ctx.translate(-Math.floor(Math.random() * 128), -Math.floor(Math.random() * 128))
  ctx.fillStyle = pat
  ctx.fillRect(0, 0, W + 128, H + 128)
  ctx.restore()
}

/* Política de autoplay: os navegadores só permitem tocar vídeo com som depois
de um gesto do utilizador. Guardamos a flag globalmente para o play() nunca
ser bloqueado (e o vídeo nunca ficar congelado numa frame parada). */
let userGestured = false
if (typeof window !== 'undefined') {
  const markGesture = () => { userGestured = true }
  window.addEventListener('pointerdown', markGesture, { capture: true })
  window.addEventListener('keydown', markGesture, { capture: true })
  window.addEventListener('touchstart', markGesture, { capture: true })
}

export default function Preview() {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const els = useRef<ElMap>(new Map())
  const rafRef = useRef(0)
  const lastT = useRef(0)

  const tl = useStore((s) => s.tl)
  const playing = useStore((s) => s.playing)
  const playhead = useStore((s) => s.playhead)
  const assetById = (id: string) => useStore.getState().assets.find((a) => a.id === id)

  // criar/atualizar elementos de mídia por clip
  useEffect(() => {
    const map = els.current
    const live = new Set<string>()
    for (const c of [...tl.video, ...tl.audio, ...tl.overlay] as (VClip | AClip | OClip)[]) {
      live.add(c.id)
      let el = map.get(c.id)
      const asset = assetById(c.assetId)
      if (!asset) continue
      if (!el || el.dataset.url !== asset.url) {
        el?.pause()
        if (asset.type === 'image') continue
        el = document.createElement(asset.type === 'audio' ? 'audio' : 'video') as HTMLVideoElement
        el.src = asset.url
        el.preload = 'auto'
        el.crossOrigin = 'anonymous'
        ;(el as HTMLVideoElement).playsInline = true
        el.muted = true // preview sem som (exportação tem som real via FFmpeg)
        el.dataset.url = asset.url
        el.onerror = () => {
          useStore.getState().setMediaError(c.id,
            `${asset.name}: falha ao carregar/decodificar (${asset.type})`)
        }
        el.onloadeddata = () => useStore.getState().setMediaError(c.id, '')
        map.set(c.id, el)
      }
    }
    for (const [k, el] of map) {
      if (!live.has(k)) { el.pause(); map.delete(k) }
    }
  }, [tl, useStore.getState().assets])

  // --- desenhar um frame no tempo t ---
  const drawFrame = (t: number) => {
    const cv = canvasRef.current
    if (!cv) return
    const [W, H] = ASPECT_SIZES[tl.aspect]
    if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H }
    const ctx = cv.getContext('2d')!
    ctx.fillStyle = '#000'
    ctx.fillRect(0, 0, W, H)

    const lay = videoLayout(tl.video)
    tl.video.forEach((c, i) => {
      const st = lay.start[i]
      const td = transDur(tl.video, i)
      const active = t >= st && t < st + c.dur
      const prevOverlap = i > 0 && td > 0 && t >= st && t < st + td
      if (!active && !prevOverlap) return
      const asset = assetById(c.assetId)
      if (!asset) return

      let alpha = 1
      // animação de entrada
      const aIn = c as any
      if (aIn.animIn && aIn.animIn !== 'none') {
        const D = aIn.animDur ?? 0.6
        const p = Math.min(1, Math.max(0, (t - st) / D))
        if (aIn.animIn === 'fade') alpha *= p
        if (aIn.animIn === 'zoom') { /* tratado no draw */ }
      }
      if (aIn.animOut && aIn.animOut !== 'none') {
        const D = aIn.animDur ?? 0.6
        const p = Math.min(1, Math.max(0, (st + c.dur - t) / D))
        if (aIn.animOut === 'fade') alpha *= p
      }

      ctx.save()
      ctx.globalAlpha = alpha
      const localT = t - st
      let scale = 1, dx = 0, dy = 0
      const D = (aIn.animDur ?? 0.6)
      if (aIn.animIn === 'zoom' && localT < D) scale = 1.25 - 0.25 * (localT / D)
      if (aIn.animOut === 'zoom' && localT > c.dur - D) scale = 1 + 0.25 * ((localT - (c.dur - D)) / D)
      if (aIn.animIn === 'slide-left' && localT < D) dx = -(1 - localT / D) * W * 0.3
      if (aIn.animIn === 'slide-right' && localT < D) dx = (1 - localT / D) * W * 0.3
      if (aIn.animIn === 'slide-up' && localT < D) dy = (1 - localT / D) * H * 0.3
      if (aIn.animIn === 'slide-down' && localT < D) dy = -(1 - localT / D) * H * 0.3

      const bt = (aIn as VClip).beauty
      const useBeauty = beautyActive(bt) && !useStore.getState().beautyCompare
      let beautyDone = false
      if (asset.type === 'image') {
        const img = new Image()
        img.src = asset.url
        if (img.complete && img.naturalWidth) {
          const proc = useBeauty ? beautyFrame(img, W, H, c.fit, scale, dx, dy, bt!) : null
          beautyDone = !!proc
          ctx.filter = filterString(aIn.filters || {})
          if (proc) ctx.drawImage(proc, 0, 0)
          else drawCover(ctx, img, W, H, c.fit, scale, dx, dy)
          ctx.filter = 'none'
        }
      } else {
        const el = els.current.get(c.id) as HTMLVideoElement | undefined
        if (el && el.readyState >= 2) {
          const proc = useBeauty ? beautyFrame(el, W, H, c.fit, scale, dx, dy, bt!, el as HTMLVideoElement) : null
          beautyDone = !!proc
          ctx.filter = filterString(aIn.filters || {})
          if (proc) ctx.drawImage(proc, 0, 0)
          else drawCover(ctx, el, W, H, c.fit, scale, dx, dy)
          ctx.filter = 'none'
        }
      }
      ctx.restore()
      if (useBeauty && !beautyDone) {
        // fallback 2D sem WebGL: brilho/contraste/calor + nitidez (aproximação)
        gradeCv!.width = W; gradeCv!.height = H
        const g2 = gradeCv!.getContext('2d')!
        g2.filter = `brightness(${(1 + ((bt!.brightness - 50) / 100) * 0.6).toFixed(3)}) contrast(${(1 + ((bt!.contrast - 50) / 100) * 0.6).toFixed(3)}) sepia(${((bt!.warmth / 100) * 0.18).toFixed(3)})`
        g2.drawImage(ctx.canvas, 0, 0)
        g2.filter = 'none'
        ctx.drawImage(gradeCv!, 0, 0)
        if (bt!.sharpen) applySharpen(ctx, W, H, bt!.sharpen)
      }

      // crossfade com clip anterior
      if (prevOverlap && i > 0) {
        const prevC = tl.video[i - 1]
        const prevAsset = assetById(prevC.assetId)
        const pAlpha = 1 - (t - st) / td
        if (prevAsset) {
          ctx.save()
          ctx.globalAlpha = pAlpha
          const pe = els.current.get(prevC.id) as HTMLVideoElement | undefined
          if (prevAsset.type === 'image') {
            const img = new Image()
            img.src = prevAsset.url
            if (img.complete && img.naturalWidth) drawCover(ctx, img, W, H, prevC.fit, 1, 0, 0)
          } else if (pe && pe.readyState >= 2) {
            drawCover(ctx, pe, W, H, prevC.fit, 1, 0, 0)
          }
          ctx.restore()
        }
      }
    })

    // retoque de pele (clip ativo) — antes dos textos para os manter nítidos
    {
      const ai = tl.video.findIndex((c, i) => t >= lay.start[i] && t < lay.start[i] + c.dur)
      const act = ai >= 0 ? (tl.video[ai] as VClip) : null
      if (act && act.retouch && act.retouch.strength > 0) applyRetouch(ctx, W, H, act.retouch)
      const afl = (act?.filters || {}) as Record<string, number>
      if (afl.sharpness) applySharpen(ctx, W, H, afl.sharpness)
      if (afl.grain) applyGrain(ctx, W, H, afl.grain)
    }

    // sobreposições (V2) — PiP, green screen (croma), imagens
    for (const c of tl.overlay as OClip[]) {
      if (t < c.start || t >= c.start + c.dur) continue
      const asset = assetById(c.assetId)
      if (!asset || asset.type === 'audio') continue
      const localT = t - c.start
      let alpha = 1
      if (c.fadeIn > 0) alpha *= Math.min(1, localT / c.fadeIn)
      if (c.fadeOut > 0) alpha *= Math.min(1, (c.dur - localT) / c.fadeOut)
      const el = els.current.get(c.id) as HTMLVideoElement | undefined
      if (asset.type === 'image') {
        const img = new Image()
        img.src = asset.url
        if (img.complete && img.naturalWidth) drawOverlay(ctx, img, c, W, H, alpha)
      } else if (el && el.readyState >= 2) {
        drawOverlay(ctx, el, c, W, H, alpha)
      }
    }

    // textos
    for (const c of tl.text as TClip[]) {
      if (t < c.start || t >= c.start + c.dur) continue
      const localT = t - c.start
      let alpha = 1
      let dy = 0
      let dx = 0
      let pop = 1
      let track = c.tracking ?? 0
      if (c.fadeIn > 0) alpha *= Math.min(1, localT / c.fadeIn)
      if (c.fadeOut > 0) alpha *= Math.min(1, (c.dur - localT) / c.fadeOut)
      if (c.animIn === 'slide' && c.fadeIn > 0) dy = (1 - Math.min(1, localT / c.fadeIn)) * H * 0.08
      if (c.animIn === 'rise' && c.fadeIn > 0) dy = (1 - Math.min(1, localT / c.fadeIn)) * H * 0.13
      if (c.animIn === 'pop' && c.fadeIn > 0) pop = 0.6 + 0.4 * Math.min(1, localT / c.fadeIn)
      if (c.animIn === 'drift') dx = ((localT / Math.max(0.5, c.dur)) - 0.5) * W * 0.09
      if (c.animOut === 'slide' && c.fadeOut > 0) dy = -(1 - Math.min(1, (c.dur - localT) / c.fadeOut)) * H * 0.08
      let cc = c
      if ((c.animIn === 'typewriter' || c.animIn === 'letters') && c.fadeIn > 0) {
        const p = Math.min(1, localT / Math.max(0.3, c.fadeIn))
        const n = Math.ceil(p * c.text.length)
        cc = { ...c, text: c.text.slice(0, n) }
        if (c.animIn === 'letters') track += (c.size * (H / 720) * 0.14) * (1 - p)
      }
      if (c.graphic) { drawGraphic(ctx, c, W, H, alpha, localT); continue }
      drawText(ctx, cc, W, H, alpha, dy, pop, dx, track)
    }
  }

  // --- sincronizar mídia com o cursor ---
  const syncMedia = (t: number, isPlaying: boolean) => {
    const lay = videoLayout(tl.video)
    const inAnyVideo = new Map<string, number>() // clipId -> local time
    tl.video.forEach((c, i) => {
      const st = lay.start[i]
      if (t >= st && t < st + c.dur) inAnyVideo.set(c.id, (t - st) * c.speed + c.srcIn)
    })
    for (const c of tl.video) {
      const el = els.current.get(c.id) as HTMLVideoElement | undefined
      if (!el || el.dataset.url === undefined) continue
      const local = inAnyVideo.get(c.id)
      if (local === undefined) {
        if (!el.paused) el.pause()
        continue
      }
      el.playbackRate = Math.max(0.25, Math.min(4, Number(c.speed) || 1))
      el.muted = !!c.muted || !userGestured
      el.volume = Math.min(1, Math.max(0, c.volume))
      const drift = Math.abs(el.currentTime - local)
      if ((c as any).reverse) {
        // reverso: o elemento não reproduz para trás → mostramos os frames por seek
        if (!el.paused) el.pause()
        if (drift > 0.08) el.currentTime = local
        continue
      }
      if (isPlaying) {
        if (drift > 0.35) el.currentTime = local
        if (el.paused) {
          el.muted = !!c.muted || !userGestured
          el.play().catch(() => {})
        }
      } else {
        if (!el.paused) el.pause()
        if (drift > 0.05) el.currentTime = local
      }
    }
    for (const c of tl.audio) {
      const el = els.current.get(c.id)
      if (!el) continue
      const active = t >= c.start && t < c.start + c.dur
      if (!active) { if (!el.paused) el.pause(); continue }
      const local = (t - c.start) * c.speed + c.srcIn
      el.playbackRate = Math.max(0.25, Math.min(4, Number(c.speed) || 1))
      const drift = Math.abs(el.currentTime - local)
      if (isPlaying) {
        if (drift > 0.35) el.currentTime = local
        if (el.paused) el.play().catch(() => {})
      } else {
        if (!el.paused) el.pause()
        if (drift > 0.05) el.currentTime = local
      }
    }
    for (const c of tl.overlay) {
      const el = els.current.get(c.id) as HTMLVideoElement | undefined
      if (!el || el.dataset.url === undefined) continue
      const active = t >= c.start && t < c.start + c.dur
      if (!active) { if (!el.paused) el.pause(); continue }
      const local = (t - c.start) * c.speed + c.srcIn
      el.muted = !!c.muted || !userGestured
      const drift = Math.abs(el.currentTime - local)
      if (isPlaying) {
        if (drift > 0.35) el.currentTime = local
        if (el.paused) {
          el.muted = !!c.muted || !userGestured
          el.play().catch(() => {})
        }
      } else {
        if (!el.paused) el.pause()
        if (drift > 0.05) el.currentTime = local
      }
    }
  }

  /* O loop tem de usar SEMPRE as funções do último render: guardamo-las em
     refs. Sem isto, o loop captura a timeline do primeiro render e durante o
     PLAY desenha a imagem antiga/estática (bug "preview como foto"). */
  const syncRef = useRef(syncMedia)
  const drawRef = useRef(drawFrame)
  syncRef.current = syncMedia
  drawRef.current = drawFrame

  // --- loop de animação ---
  useEffect(() => {
    let raf = 0
    const loop = (now: number) => {
      const st = useStore.getState()
      const dt = lastT.current ? Math.min(0.1, (now - lastT.current) / 1000) : 0
      lastT.current = now
      if (st.playing) {
        const dur = timelineDuration(st.tl)
        let nt = st.playhead + dt
        if (nt >= dur) { nt = dur; st.setPlaying(false) }
        useStore.setState({ playhead: nt })
        syncRef.current(nt, true)
        drawRef.current(nt)
      }
      raf = requestAnimationFrame(loop)
    }
    raf = requestAnimationFrame(loop)
    return () => cancelAnimationFrame(raf)
  }, [])

  // redesenhar quando algo muda (pausado)
  const beautyCompare = useStore((s) => s.beautyCompare)
  useEffect(() => {
    if (!playing) {
      syncMedia(playhead, false)
      drawFrame(playhead)
    }
  }, [tl, playhead, playing, beautyCompare, useStore.getState().assets])

  // redesenhar quando o cursor muda (pausado)
  useEffect(() => { drawFrame(playhead) }, [playhead])

  const togglePlay = () => {
    const st = useStore.getState()
    const dur = timelineDuration(st.tl)
    if (!st.playing && st.playhead >= dur - 0.01) st.setPlayhead(0)
    st.setPlaying(!st.playing)
    if (st.playing) return
    lastT.current = 0
    syncMedia(st.playhead, true)
    drawFrame(st.playhead)
  }

  const dur = timelineDuration(tl)
  const [W, H] = ASPECT_SIZES[tl.aspect]

  const errors = Object.values(useStore((s) => s.mediaErrors)).filter(Boolean)
  const activeClip = tl.video.findIndex((c, i) => playhead >= layFor(tl.video).start[i] && playhead < layFor(tl.video).start[i] + c.dur)
  const activeAsset = activeClip >= 0
    ? useStore.getState().assets.find((a) => a.id === tl.video[activeClip].assetId)
    : undefined

  // --- gestos de toque: arrastar texto/overlay com o dedo + pinça para o tamanho ---
  const gesture = useRef({
    pointers: new Map<number, { x: number; y: number }>(),
    target: null as null | { kind: 'text' | 'overlay'; id: string },
    orig: { x: 0, y: 0, size: 0, scale: 0 },
    startMid: { x: 0, y: 0 },
    pinch0: 0,
    rect: null as DOMRect | null,
    snapped: false,
  })

  const hitTest = (fx: number, fy: number): { kind: 'text' | 'overlay'; id: string } | null => {
    const st = useStore.getState()
    const t = st.playhead
    const [w, h] = ASPECT_SIZES[st.tl.aspect]
    const cands: { kind: 'text' | 'overlay'; id: string; d: number }[] = []
    for (const c of st.tl.text) {
      if (t >= c.start && t < c.start + c.dur) cands.push({ kind: 'text', id: c.id, d: Math.hypot((fx - c.x) * w, (fy - c.y) * h) })
    }
    for (const c of st.tl.overlay) {
      if (t >= c.start && t < c.start + c.dur) cands.push({ kind: 'overlay', id: c.id, d: Math.hypot((fx - c.x) * w, (fy - c.y) * h) })
    }
    if (!cands.length) return null
    cands.sort((a, b) => a.d - b.d)
    return cands[0].d <= Math.max(w, h) * 0.22 ? { kind: cands[0].kind, id: cands[0].id } : null
  }

  const grabTarget = (target: { kind: 'text' | 'overlay'; id: string }) => {
    const st = useStore.getState()
    const clip: any = target.kind === 'text'
      ? st.tl.text.find((c) => c.id === target.id)
      : st.tl.overlay.find((c) => c.id === target.id)
    if (!clip) return false
    const g = gesture.current
    g.target = target
    g.orig = { x: clip.x, y: clip.y, size: (clip as TClip).size ?? 0, scale: (clip as OClip).scale ?? 0 }
    g.snapped = false
    return true
  }

  const selFallback = () => {
    const sel = useStore.getState().sel
    return sel && (sel.kind === 'text' || sel.kind === 'overlay') ? { kind: sel.kind, id: sel.id } : null
  }

  const onCanvasPointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const g = gesture.current
    g.rect = e.currentTarget.getBoundingClientRect()
    g.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY })
    try { e.currentTarget.setPointerCapture(e.pointerId) } catch { /* ignorar */ }
    if (g.pointers.size === 1) {
      const fx = (e.clientX - g.rect.left) / g.rect.width
      const fy = (e.clientY - g.rect.top) / g.rect.height
      const target = hitTest(fx, fy) || selFallback()
      if (!target || !grabTarget(target)) return
      g.startMid = { x: e.clientX, y: e.clientY }
      g.pinch0 = 0
      useStore.getState().setSel({ kind: g.target!.kind, id: g.target!.id })
    } else if (g.pointers.size === 2) {
      if (!g.target) {
        const fb = selFallback()
        if (!fb || !grabTarget(fb)) return
      }
      const [a, b] = [...g.pointers.values()]
      g.pinch0 = Math.max(1, Math.hypot(a.x - b.x, a.y - b.y))
      g.startMid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }
    }
  }

  const onCanvasPointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const g = gesture.current
    if (!g.pointers.has(e.pointerId)) return
    g.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY })
    if (!g.target || !g.rect) return
    const st = useStore.getState()
    const clamp01 = (v: number) => Math.min(1, Math.max(0, v))
    if (g.pointers.size >= 2 && g.pinch0 > 0) {
      const [a, b] = [...g.pointers.values()]
      const ratio = Math.max(0.05, Math.hypot(a.x - b.x, a.y - b.y) / g.pinch0)
      const mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }
      const dx = (mid.x - g.startMid.x) / g.rect.width
      const dy = (mid.y - g.startMid.y) / g.rect.height
      if (!g.snapped) { st.snapshot(); g.snapped = true }
      if (g.target.kind === 'text') {
        st.patchClip('text', g.target.id, {
          x: clamp01(g.orig.x + dx),
          y: clamp01(g.orig.y + dy),
          size: Math.round(Math.min(160, Math.max(20, g.orig.size * ratio))),
        }, false)
      } else {
        st.patchClip('overlay', g.target.id, {
          x: clamp01(g.orig.x + dx),
          y: clamp01(g.orig.y + dy),
          scale: Math.min(1, Math.max(0.05, g.orig.scale * ratio)),
        }, false)
      }
    } else if (g.pointers.size === 1) {
      const dx = (e.clientX - g.startMid.x) / g.rect.width
      const dy = (e.clientY - g.startMid.y) / g.rect.height
      if (Math.abs(dx) < 0.004 && Math.abs(dy) < 0.004) return
      if (!g.snapped) { st.snapshot(); g.snapped = true }
      st.patchClip(g.target.kind, g.target.id, { x: clamp01(g.orig.x + dx), y: clamp01(g.orig.y + dy) }, false)
    }
  }

  const endCanvasPointer = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const g = gesture.current
    g.pointers.delete(e.pointerId)
    if (g.pointers.size === 0) {
      if (g.target) drawFrame(useStore.getState().playhead)
      g.target = null
      g.snapped = false
      g.pinch0 = 0
    } else if (g.pointers.size === 1 && g.target) {
      const [p] = [...g.pointers.values()]
      g.pinch0 = 0
      g.startMid = { x: p.x, y: p.y }
      const st = useStore.getState()
      const clip: any = g.target.kind === 'text'
        ? st.tl.text.find((c) => c.id === g.target!.id)
        : st.tl.overlay.find((c) => c.id === g.target!.id)
      if (clip) g.orig = { x: clip.x, y: clip.y, size: (clip as TClip).size ?? g.orig.size, scale: (clip as OClip).scale ?? g.orig.scale }
    }
  }

  return (
    <div className="preview-wrap" onPointerDown={(e) => { /* evita selecionar */ }}>
      <div className="preview-stage">
        <canvas ref={canvasRef} className={tl.aspect === '9:16' || tl.aspect === '4:5' ? 'tall' : ''}
          aria-label={`Pré-visualização ${W} por ${H}, proporção ${tl.aspect}. Toque no texto para selecionar; arraste para mover; pinça para redimensionar.`}
          data-testid="preview-canvas" style={{ touchAction: 'none' }}
          onPointerDown={onCanvasPointerDown} onPointerMove={onCanvasPointerMove}
          onPointerUp={endCanvasPointer} onPointerCancel={endCanvasPointer} />
      </div>
      <div className="gesture-hint" data-testid="preview-gesture-hint" role="note">
        👆 Arrasta a legenda/título com o dedo para mover · pinça com 2 dedos para aumentar/diminuir
      </div>
      {errors.length > 0 && (
        <div className="preview-errors" role="alert" data-testid="preview-errors">
          {errors.map((m, i) => <p key={i}>⚠️ {m}</p>)}
        </div>
      )}
      <div className="preview-controls">
        <button className="btn icon" onClick={() => useStore.getState().setPlayhead(0)} title="Início"
          aria-label="Ir para o início" data-testid="btn-preview-start">⏮</button>
        <button className="btn icon primary" onClick={togglePlay} title="Reproduzir/Pausar (Espaço)"
          aria-label={playing ? 'Pausar' : 'Reproduzir'} data-testid="btn-preview-play">
          {playing ? '⏸' : '▶'}
        </button>
        <span className="time" data-testid="preview-time">{fmt(playhead)} / {fmt(dur)}</span>
        <span className="res" data-testid="preview-res">{W}×{H}</span>
        {activeAsset && (
          <span className="res" data-testid="preview-clip-streams"
            title="Faixas do clip ativo">
            {activeAsset.type === 'image' ? 'imagem'
              : `${activeAsset.hasVideo ? 'vídeo' : ''}${activeAsset.hasVideo && activeAsset.hasAudio ? '+' : ''}${activeAsset.hasAudio ? 'áudio' : ''}`}
          </span>
        )}
      </div>
    </div>
  )
}

/** Desenha uma sobreposição escalada e posicionada; aplica croma key por píxel se ativo. */
const ovCv = typeof document !== 'undefined' ? document.createElement('canvas') : null
function drawOverlay(
  ctx: CanvasRenderingContext2D, src: CanvasImageSource,
  c: OClip, W: number, H: number, alpha: number,
) {
  if (!ovCv) return
  const sw = (src as any).videoWidth || (src as any).naturalWidth || 1
  const sh = (src as any).videoHeight || (src as any).naturalHeight || 1
  const w = Math.max(8, Math.round(W * c.scale))
  const h = Math.max(8, Math.round(w * (sh / sw)))
  const dx = Math.round(c.x * W - w / 2)
  const dy = Math.round(c.y * H - h / 2)
  if (!c.chroma) {
    ctx.save()
    ctx.globalAlpha = Math.max(0, Math.min(1, alpha))
    ctx.drawImage(src, dx, dy, w, h)
    ctx.restore()
    return
  }
  // croma key: transparência por distância de cor (espaço rg aproximado, igual ao chromakey do FFmpeg)
  ovCv.width = w; ovCv.height = h
  const oc = ovCv.getContext('2d')!
  oc.clearRect(0, 0, w, h)
  oc.drawImage(src, 0, 0, w, h)
  const img = oc.getImageData(0, 0, w, h)
  const d = img.data
  const [kr, kg, kb] = hexRGB(c.chroma.color)
  const key = rgKey(kr, kg, kb)
  const sim = c.chroma.similarity * 582 // similaridade 0..1 → distância rg (máx √3² escalado)
  const blend = Math.max(0.001, c.chroma.blend) * 582
  for (let i = 0; i < d.length; i += 4) {
    if (d[i + 3] === 0) continue
    const dist = rgDist(d[i], d[i + 1], d[i + 2], key)
    if (dist < sim) d[i + 3] = 0
    else if (dist < sim + blend) d[i + 3] = Math.round(d[i + 3] * (dist - sim) / blend)
  }
  oc.putImageData(img, 0, 0)
  ctx.save()
  ctx.globalAlpha = Math.max(0, Math.min(1, alpha))
  ctx.drawImage(ovCv, dx, dy)
  ctx.restore()
}

/** Par (r-g normalizado) do chromakey do FFmpeg. */
function rgKey(r: number, g: number, b: number): [number, number] {
  const s = r + g + b || 1
  return [r / s, g / s]
}
function rgDist(r: number, g: number, b: number, key: [number, number]): number {
  const [ur, ug] = rgKey(r, g, b)
  return Math.hypot(ur - key[0], ug - key[1]) * 255
}
function hexRGB(hex: string): [number, number, number] {
  const h = (hex || '#00b140').replace('#', '')
  const n = parseInt(h.length === 3 ? h.split('').map((x) => x + x).join('') : h, 16)
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
}

/** Inícios efetivos dos clips de vídeo (igual a videoLayout, evita import circular no JSX). */
function layFor(video: VClip[]): { start: number[] } {
  const start: number[] = []
  let acc = 0
  video.forEach((c, i) => {
    start.push(acc)
    const nx = video[i + 1]
    const td = c.transition && c.transition.type !== 'none' && nx
      ? Math.min(c.transition.dur, c.dur / 2, nx.dur / 2) : 0
    acc += c.dur - td
  })
  return { start }
}

function fmt(s: number) {
  const m = Math.floor(s / 60), ss = Math.floor(s % 60), cs = Math.floor((s % 1) * 10)
  return `${m}:${String(ss).padStart(2, '0')}.${cs}`
}

function drawCover(
  ctx: CanvasRenderingContext2D,
  src: CanvasImageSource & { width?: number; height?: number; naturalWidth?: number; naturalHeight?: number; videoWidth?: number; videoHeight?: number },
  W: number, H: number,
  fit: 'cover' | 'contain',
  scale: number, dx: number, dy: number,
) {
  const sw = (src as any).videoWidth || (src as any).naturalWidth || (src as any).width || 1
  const sh = (src as any).videoHeight || (src as any).naturalHeight || (src as any).height || 1
  const sr = sw / sh, dr = W / H
  let w: number, h: number
  if (fit === 'cover' ? sr > dr : sr < dr) { h = H; w = h * sr } else { w = W; h = w / sr }
  if (fit === 'cover' ? false : false) { /* noop */ }
  w *= scale; h *= scale
  ctx.drawImage(src as any, (W - w) / 2 + dx, (H - h) / 2 + dy, w, h)
}

export function drawText(
  ctx: CanvasRenderingContext2D, c: TClip,
  W: number, H: number, alpha: number, dy: number, pop: number,
  dx = 0, track = 0,
) {
  const size = c.size * (H / 720)
  ctx.save()
  ctx.globalAlpha = Math.max(0, Math.min(1, alpha))
  ctx.translate(dx, dy)
  ctx.scale(pop, pop)
  ctx.font = `${c.italic ? 'italic ' : ''}${c.bold ? '700' : '400'} ${size}px ${c.font}, Arial, sans-serif`
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  const lines = c.vertical ? Array.from(c.text.replace(/ /g, '\u2002')) : c.text.split('\n')
  const cx = c.x * W
  const cy = c.y * H
  const lh = c.vertical ? size * 1.06 : size * 1.25
  const total = lines.length * lh
  lines.forEach((line, i) => {
    const y = cy - total / 2 + lh * (i + 0.5)
    if (c.bg) {
      const w = ctx.measureText(line).width + (track ? track * Math.max(0, line.length - 1) : 0)
      const pad = c.glass ? size * 0.55 : size * 0.45
      const bx = cx - w / 2 - pad
      const by = y - size * 0.75
      const bw = w + pad * 2
      const bh = size * 1.5
      const rad = c.glass ? ((c.bgRadius ?? 14) * (H / 720)) : size * 0.25
      if (c.glass) {
        // Liquid Glass: vidro fosco translúcido com brilho e contorno
        const grad = ctx.createLinearGradient(bx, by, bx, by + bh)
        grad.addColorStop(0, `rgba(255,255,255,${0.16 * (0.5 + c.bgAlpha)})`)
        grad.addColorStop(0.5, hexA(c.bgColor, c.bgAlpha))
        grad.addColorStop(1, hexA(c.bgColor, Math.max(0.12, c.bgAlpha - 0.08)))
        roundRect(ctx, bx, by, bw, bh, rad)
        ctx.fillStyle = grad
        ctx.fill()
        roundRect(ctx, bx + 1, by + 1, bw - 2, bh - 2, rad)
        ctx.strokeStyle = hexA(c.borderColor || '#ffffff', c.borderAlpha ?? 0.35)
        ctx.lineWidth = Math.max(1, size * 0.035)
        ctx.stroke()
      } else {
        ctx.fillStyle = hexA(c.bgColor, c.bgAlpha)
        roundRect(ctx, bx, by, bw, bh, rad)
        ctx.fill()
      }
    }
    ctx.shadowColor = 'rgba(0,0,0,0.55)'
    ctx.shadowBlur = size * 0.12
    ctx.fillStyle = c.color
    if (track > 0.5 && !c.vertical) {
      const chars = Array.from(line)
      const gap = track
      let widths = 0
      for (const ch of chars) widths += ctx.measureText(ch).width + gap
      widths -= gap
      let px = cx - widths / 2
      ctx.textAlign = 'left'
      for (const ch of chars) {
        ctx.fillText(ch, px, y)
        px += ctx.measureText(ch).width + gap
      }
      ctx.textAlign = 'center'
    } else {
      ctx.fillText(line, cx, y)
    }
  })
  if (c.flipY) {
    // reflexo espelhado por baixo do título (desvanece para baixo)
    const reflY = cy + total / 2 + size * 0.75
    const grad = ctx.createLinearGradient(0, reflY - size * 0.6, 0, reflY + size * 0.6)
    const a0 = 0.32
    grad.addColorStop(0, `rgba(255,255,255,${a0})`)
    grad.addColorStop(1, 'rgba(255,255,255,0)')
    ctx.save()
    ctx.globalAlpha *= 0.5
    ctx.translate(0, reflY)
    ctx.scale(1, -1)
    ctx.translate(0, -reflY)
    ctx.fillStyle = grad
    for (let i = 0; i < lines.length; i++) {
      const y = reflY - total / 2 + lh * (i + 0.5)
      ctx.fillText(lines[i], cx, y)
    }
    ctx.restore()
  }
  ctx.restore()
}

/** Gráficos editoriais: moldura fina, mira, linha de composição, círculo. */
export function drawGraphic(
  ctx: CanvasRenderingContext2D, c: TClip,
  W: number, H: number, alpha: number, localT: number,
) {
  ctx.save()
  ctx.globalAlpha = Math.max(0, Math.min(1, alpha))
  const icy = c.color || '#bfe3ff'
  const lw = Math.max(1.2, H / 540)
  ctx.strokeStyle = hexA(icy, 0.95)
  ctx.fillStyle = hexA(icy, 0.95)
  ctx.lineWidth = lw
  if (c.graphic === 'frame') {
    const ix = W * 0.045, iy = H * 0.05
    // um canto abre e fecha com o tempo (batida)
    const beat = Math.sin(localT * Math.PI * 2 / 1.2)
    const open = 0.06 + 0.03 * beat
    const bx = ix, by = iy, bw = W - ix * 2, bh = H - iy * 2
    const cl = bw * open
    ctx.beginPath()
    ctx.moveTo(bx + cl, by)
    ctx.lineTo(bx + bw, by)
    ctx.lineTo(bx + bw, by + bh)
    ctx.lineTo(bx, by + bh)
    ctx.lineTo(bx, by)
    ctx.lineTo(bx + cl, by)
    ctx.stroke()
  } else if (c.graphic === 'brackets') {
    const cw = W * 0.14, chh = H * 0.075
    const bx = (c.x - 0.5) * W * 0.9, by = (c.y - 0.5) * H * 0.9
    const L = Math.min(cw, chh) * 0.42
    ctx.beginPath()
    ctx.moveTo(bx - cw / 2 + L, by - chh / 2); ctx.lineTo(bx - cw / 2, by - chh / 2); ctx.lineTo(bx - cw / 2, by + chh / 2); ctx.lineTo(bx - cw / 2 + L, by + chh / 2)
    ctx.moveTo(bx + cw / 2 - L, by - chh / 2); ctx.lineTo(bx + cw / 2, by - chh / 2); ctx.lineTo(bx + cw / 2, by + chh / 2); ctx.lineTo(bx + cw / 2 - L, by + chh / 2)
    ctx.stroke()
  } else if (c.graphic === 'line') {
    // linha que se desenha da esquerda para a direita
    const p = c.fadeIn > 0 ? Math.min(1, localT / c.fadeIn) : 1
    const y = c.y * H
    const w = W * 0.62 * p
    ctx.beginPath()
    ctx.moveTo(W / 2 - w / 2, y)
    ctx.lineTo(W / 2 + w / 2, y)
    ctx.stroke()
  } else if (c.graphic === 'circle') {
    const r = Math.min(W, H) * 0.14
    ctx.beginPath()
    ctx.arc(c.x * W, c.y * H, r, 0, Math.PI * 2)
    ctx.stroke()
  }
  ctx.restore()
}

function hexA(hex: string, a: number) {
  const h = hex.replace('#', '')
  const n = parseInt(h.length === 3 ? h.split('').map((x) => x + x).join('') : h, 16)
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`
}

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath()
  ctx.moveTo(x + r, y)
  ctx.arcTo(x + w, y, x + w, y + h, r)
  ctx.arcTo(x + w, y + h, x, y + h, r)
  ctx.arcTo(x, y + h, x, y, r)
  ctx.arcTo(x, y, x + w, y, r)
  ctx.closePath()
}
