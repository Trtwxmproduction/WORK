export type Asset = {
  id: string
  name: string
  type: 'video' | 'audio' | 'image'
  url: string
  thumb?: string
  duration: number
  width: number
  height: number
  hasVideo: boolean
  hasAudio: boolean
}

export type TransitionType =
  | 'none' | 'fade' | 'fadeblack' | 'fadewhite' | 'fadefast' | 'fadeslow' | 'fadegrays'
  | 'wipeleft' | 'wiperight' | 'wipeup' | 'wipedown'
  | 'wipetl' | 'wipetr' | 'wipebl' | 'wipebr'
  | 'slideleft' | 'slideright' | 'slideup' | 'slidedown'
  | 'circleopen' | 'circleclose' | 'circlecrop' | 'rectcrop'
  | 'dissolve' | 'pixelize' | 'radial' | 'hblur' | 'distance'
  | 'smoothleft' | 'smoothright' | 'smoothup' | 'smoothdown'
  | 'horzopen' | 'horzclose' | 'vertopen' | 'vertclose'
  | 'diagtl' | 'diagtr' | 'diagbl' | 'diagbr'
  | 'hlslice' | 'hrslice' | 'vuslice' | 'vdslice'
  | 'squeezeh' | 'squeezev' | 'zoomin'
  | 'hlwind' | 'hrwind' | 'vuwind' | 'vdwind'
  | 'coverleft' | 'coverright' | 'coverup' | 'coverdown'
  | 'revealleft' | 'revealright' | 'revealup' | 'revealdown'

export type Transition = { type: TransitionType; dur: number }

export type VClip = {
  id: string
  kind: 'video'
  assetId: string
  dur: number
  srcIn: number
  speed: number
  volume: number
  muted: boolean
  fadeIn: number
  fadeOut: number
  fit: 'cover' | 'contain'
  transition: Transition
  /** filtros de cor (presets + manuais) — mesma convenção do eq do FFmpeg */
  filters?: Record<string, number>
  /** animações motion-graphics de entrada/saída */
  animIn?: string
  animOut?: string
  animDur?: number
  /** retoque de pele: oval de suavização (frações do frame; r = fração da altura) */
  retouch?: { strength: number; x: number; y: number; r: number }
  /** beleza fase 1 (WebGL): retouch/glow/sharpen 0..100; brightness/contrast 0..100 (50 = neutro); warmth 0..100 */
  beauty?: Beauty
  /** reproduzir ao contrário (reverso) */
  reverse?: boolean
  /** estabilização vidstab: força usada na análise (baixa|media|alta) */
  stab?: 'baixa' | 'media' | 'alta' | null
}

export type AClip = {
  id: string
  kind: 'audio'
  assetId: string
  start: number
  dur: number
  srcIn: number
  speed: number
  volume: number
  fadeIn: number
  fadeOut: number
}

export type TClip = {
  id: string
  kind: 'text'
  text: string
  start: number
  dur: number
  x: number // 0..1 fração da largura
  y: number // 0..1 fração da altura
  size: number
  color: string
  bg: boolean
  bgColor: string
  bgAlpha: number
  bold: boolean
  italic: boolean
  font: string
  fadeIn: number
  fadeOut: number
  animIn: string
  animOut: string
  glass?: boolean
  bgRadius?: number
  borderColor?: string
  borderAlpha?: number
  /** texto vertical (letras empilhadas, ex.: lateral do frame) */
  vertical?: boolean
  /** reflexo espelhado por baixo do título */
  flipY?: boolean
  /** espaçamento entre letras (fração do tamanho da fonte) */
  tracking?: number
  /** gráfico editorial em vez de texto: moldura, mira, linha ou círculo */
  graphic?: 'frame' | 'brackets' | 'line' | 'circle'
}

export type Beauty = {
  retouch: number
  glow: number
  sharpen: number
  brightness: number
  contrast: number
  warmth: number
  // fase 2 — rosto e maquilhagem (0..100)
  slim: number
  jaw: number
  eyeSize: number
  noseW: number
  lipFull: number
  lipTint: number
  blush: number
  shadow: number
}

export const BEAUTY_DEFAULT: Beauty = {
  retouch: 0, glow: 0, sharpen: 0, brightness: 50, contrast: 50, warmth: 0,
  slim: 0, jaw: 0, eyeSize: 0, noseW: 0, lipFull: 0,
  lipTint: 0, blush: 0, shadow: 0,
}

export type Chroma = { color: string; similarity: number; blend: number }

export type OClip = {
  id: string
  kind: 'overlay'
  assetId: string
  start: number
  dur: number
  srcIn: number
  speed: number
  x: number // 0..1 posição do centro (fração da largura)
  y: number // 0..1 posição do centro (fração da altura)
  scale: number // 0.05..1 — largura do overlay como fração do frame
  muted: boolean
  volume: number
  fadeIn: number
  fadeOut: number
  fit: 'cover' | 'contain'
  chroma?: Chroma | null
}

export type Clip = VClip | AClip | TClip | OClip

export type Timeline = {
  fps: number
  aspect: '16:9' | '9:16' | '1:1' | '4:5'
  video: VClip[]
  audio: AClip[]
  text: TClip[]
  overlay: OClip[]
}

export type SelKind = 'video' | 'audio' | 'text' | 'overlay'
export type Selection = { kind: SelKind; id: string } | null

export const ASPECT_SIZES: Record<string, [number, number]> = {
  '16:9': [1280, 720],
  '9:16': [720, 1280],
  '1:1': [1080, 1080],
  '4:5': [864, 1080],
}

export const uid = () => Math.random().toString(36).slice(2, 10)

export function emptyTimeline(): Timeline {
  return { fps: 30, aspect: '16:9', video: [], audio: [], text: [], overlay: [] }
}

/** Duração de transição efetiva entre clip i e i+1. */
export function transDur(video: VClip[], i: number): number {
  const c = video[i]
  const nx = video[i + 1]
  if (!c || !nx || !c.transition || c.transition.type === 'none') return 0
  return Math.min(c.transition.dur, c.dur / 2, nx.dur / 2)
}

/** Início efetivo de cada clip de vídeo na saída (com transições subtraídas). */
export function videoLayout(video: VClip[]): { start: number[]; total: number } {
  const start: number[] = []
  let acc = 0
  let tdTotal = 0
  video.forEach((c, i) => {
    start.push(acc)
    const td = transDur(video, i)
    tdTotal += td
    acc += c.dur - td
  })
  return { start, total: Math.max(0, acc) }
}

export function timelineDuration(tl: Timeline): number {
  const v = videoLayout(tl.video).total
  const a = tl.audio.reduce((m, c) => Math.max(m, c.start + c.dur), 0)
  const t = tl.text.reduce((m, c) => Math.max(m, c.start + c.dur), 0)
  const o = tl.overlay.reduce((m, c) => Math.max(m, c.start + c.dur), 0)
  return Math.max(v, a, t, o, 0)
}

export function fmtTime(s: number): string {
  if (!isFinite(s) || s < 0) s = 0
  const m = Math.floor(s / 60)
  const sec = Math.floor(s % 60)
  const cs = Math.floor((s % 1) * 100)
  return `${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}.${String(cs).padStart(2, '0')}`
}
