/**
 * Face tracking (Fase 2) — MediaPipe Face Landmarker, fully local.
 *
 * - tasks-vision WASM served from /mediapipe/wasm (offline, no CDN)
 * - model from /models/face_landmarker.task (committed to the repo)
 * - detection on a downscaled frame (~640px long side), landmarks mapped
 *   back by normalized coordinates
 * - One Euro filter smoothing per tracked point to avoid jitter
 * - up to 3 faces; feature points derived from landmarks: face oval,
 *   eyes (iris), nose, lips, cheeks, jaw
 */

import type { FaceLandmarker as FMLandmarker } from '@mediapipe/tasks-vision'

export type Pt = { x: number; y: number }

export type FaceData = {
  oval: { cx: number; cy: number; rx: number; ry: number; ang: number }
  faceR: number
  eyeL: Pt
  eyeR: Pt
  nose: Pt
  lip: Pt
  cheekL: Pt
  cheekR: Pt
  jaw: Pt
}

/** Filtro One Euro — suavização adaptativa (pouco atraso em movimentos rápidos). */
class OneEuro {
  private hatX: number | null = null
  private dHat = 0
  private lastT = 0
  constructor(private minCutoff = 1.1, private beta = 0.045) { }
  private alpha(cutoff: number, dt: number) {
    const tau = 1 / (2 * Math.PI * cutoff)
    return 1 / (1 + tau / dt)
  }
  filter(x: number, t: number) {
    if (this.hatX === null) { this.hatX = x; this.lastT = t; return x }
    const dt = Math.min(0.2, Math.max(1e-3, (t - this.lastT) / 1000))
    this.lastT = t
    const dx = (x - this.hatX) / dt
    const aD = this.alpha(1.2, dt)
    this.dHat = this.dHat + aD * (dx - this.dHat)
    const a = this.alpha(this.minCutoff + this.beta * Math.abs(this.dHat), dt)
    this.hatX = this.hatX + a * (x - this.hatX)
    return this.hatX
  }
}

let landmarker: FMLandmarker | null = null
let loading: Promise<FMLandmarker | null> | null = null
let failed = false

async function getLandmarker(): Promise<FMLandmarker | null> {
  if (landmarker) return landmarker
  if (failed) return null
  if (!loading) {
    loading = (async () => {
      try {
        // import dinâmico: o tasks-vision só entra em cena quando se usa beleza
        const vision = await import('@mediapipe/tasks-vision')
        const fileset = await vision.FilesetResolver.forVisionTasks('/mediapipe/wasm')
        landmarker = await vision.FaceLandmarker.createFromOptions(fileset, {
          baseOptions: { modelAssetPath: '/models/face_landmarker.task', delegate: 'GPU' },
          runningMode: 'VIDEO',
          numFaces: 3,
        })
        return landmarker
      } catch {
        failed = true
        return null
      }
    })()
  }
  return loading
}

export async function faceTrackerReady(): Promise<boolean> {
  return !!(await getLandmarker())
}

export function faceTrackerFailed(): boolean {
  return failed
}

// suavização por rosto (até 3) — criada à medida que aparecem
const smoothers: OneEuro[][] = []
const DETECT_KEYS = [10, 152, 234, 454, 468, 473, 1, 61, 291, 13, 14, 50, 280, 172, 397] as const

function smoothFace(lm: { x: number; y: number }[], fi: number, t: number): FaceData | null {
  const P = (i: number) => ({ x: lm[i].x, y: lm[i].y })
  const keyPts = DETECT_KEYS.map(P)
  while (smoothers.length <= fi) smoothers.push(DETECT_KEYS.map(() => new OneEuro()))
  const sm = smoothers[fi]
  const S = keyPts.map((p, i) => ({ x: sm[i * 2].filter(p.x, t), y: sm[i * 2 + 1].filter(p.y, t) }))
  const [top, chin, sideL, sideR, irisL, irisR, nose, lipL, lipR, lipU, lipD, cheekL, cheekR, jawL, jawR] = S
  const cx = (top.x + chin.x) / 2
  const cy = (top.y + chin.y) / 2
  const w = Math.hypot(sideR.x - sideL.x, sideR.y - sideL.y)
  const h = Math.hypot(chin.x - top.x, chin.y - top.y)
  return {
    oval: { cx, cy, rx: Math.max(0.04, w * 0.52), ry: Math.max(0.05, h * 0.52), ang: Math.atan2(sideR.y - sideL.y, sideR.x - sideL.x) },
    faceR: Math.max(0.05, w),
    eyeL: irisL, eyeR: irisR, nose,
    lip: { x: (lipL.x + lipR.x) / 2, y: (lipU.y + lipD.y) / 2 },
    cheekL, cheekR,
    jaw: { x: (jawL.x + jawR.x) / 2, y: chin.y * 0.75 + jawL.y * 0.25 },
  }
}

// --- cache de deteção por elemento de vídeo (não repetir no mesmo frame) ---
type CacheEntry = { faces: FaceData[]; at: number; srcTime: number }
const cache = new Map<HTMLVideoElement, CacheEntry>()
const small = typeof document !== 'undefined' ? document.createElement('canvas') : null
const sctx = small?.getContext('2d', { willReadFrequently: false }) || null

/** Deteção suavizada no frame atual do vídeo (usa cache se o tempo não avançou). */
export function detectFaces(el: HTMLVideoElement): FaceData[] {
  if (!landmarker) { void getLandmarker(); return [] }
  const lm = landmarker
  if (!small || !sctx || el.readyState < 2 || !el.videoWidth) return []
  const now = performance.now()
  const prev = cache.get(el)
  if (prev && el.currentTime === prev.srcTime && now - prev.at < 400) return prev.faces
  const LW = 640
  const LH = Math.max(2, Math.round((LW * el.videoHeight) / el.videoWidth))
  if (small.width !== LW || small.height !== LH) { small.width = LW; small.height = LH }
  sctx.drawImage(el, 0, 0, LW, LH)
  let res
  try {
    res = lm.detectForVideo(small, now)
  } catch {
    return prev?.faces || []
  }
  const faces: FaceData[] = []
  const sets = res.faceLandmarks || []
  for (let i = 0; i < Math.min(3, sets.length); i++) {
    const f = smoothFace(sets[i], i, now)
    if (f) faces.push(f)
  }
  cache.set(el, { faces, at: now, srcTime: el.currentTime })
  return faces
}

export function lastFaceCount(el: HTMLVideoElement): number {
  return cache.get(el)?.faces.length || 0
}
