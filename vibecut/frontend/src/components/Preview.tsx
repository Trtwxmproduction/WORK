import { useEffect, useRef } from 'react'
import { useStore } from '../store'
import { ASPECT_SIZES, timelineDuration, videoLayout, transDur, VClip, TClip, AClip } from '../types'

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
  return parts.join(' ') || 'none'
}

type ElMap = Map<string, HTMLVideoElement | HTMLAudioElement>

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
    for (const c of [...tl.video, ...tl.audio] as (VClip | AClip)[]) {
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

      if (asset.type === 'image') {
        const img = new Image()
        img.src = asset.url
        if (img.complete && img.naturalWidth) {
          ctx.filter = filterString(aIn.filters || {})
          drawCover(ctx, img, W, H, c.fit, scale, dx, dy)
          ctx.filter = 'none'
        }
      } else {
        const el = els.current.get(c.id) as HTMLVideoElement | undefined
        if (el && el.readyState >= 2) {
          ctx.filter = filterString(aIn.filters || {})
          drawCover(ctx, el, W, H, c.fit, scale, dx, dy)
          ctx.filter = 'none'
        }
      }
      ctx.restore()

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
    }

    // textos
    for (const c of tl.text as TClip[]) {
      if (t < c.start || t >= c.start + c.dur) continue
      const localT = t - c.start
      let alpha = 1
      let dy = 0
      let pop = 1
      if (c.fadeIn > 0) alpha *= Math.min(1, localT / c.fadeIn)
      if (c.fadeOut > 0) alpha *= Math.min(1, (c.dur - localT) / c.fadeOut)
      if (c.animIn === 'slide' && c.fadeIn > 0) dy = (1 - Math.min(1, localT / c.fadeIn)) * H * 0.08
      if (c.animIn === 'pop' && c.fadeIn > 0) pop = 0.6 + 0.4 * Math.min(1, localT / c.fadeIn)
      if (c.animOut === 'slide' && c.fadeOut > 0) dy = -(1 - Math.min(1, (c.dur - localT) / c.fadeOut)) * H * 0.08
      drawText(ctx, c, W, H, alpha, dy, pop)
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
      el.playbackRate = c.speed
      el.muted = !!c.muted
      el.volume = Math.min(1, Math.max(0, c.volume))
      const drift = Math.abs(el.currentTime - local)
      if (isPlaying) {
        if (drift > 0.35) el.currentTime = local
        if (el.paused) el.play().catch(() => {})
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
      el.playbackRate = c.speed
      const drift = Math.abs(el.currentTime - local)
      if (isPlaying) {
        if (drift > 0.35) el.currentTime = local
        if (el.paused) el.play().catch(() => {})
      } else {
        if (!el.paused) el.pause()
        if (drift > 0.05) el.currentTime = local
      }
    }
  }

  // --- loop de animação ---
  useEffect(() => {
    const loop = (now: number) => {
      const st = useStore.getState()
      const dt = lastT.current ? (now - lastT.current) / 1000 : 0
      lastT.current = now
      if (st.playing) {
        const dur = timelineDuration(st.tl)
        let nt = st.playhead + dt
        if (nt >= dur) { nt = dur; st.setPlaying(false) }
        useStore.setState({ playhead: nt })
        syncMedia(nt, true)
        drawFrame(nt)
      }
      rafRef.current = requestAnimationFrame(loop)
    }
    rafRef.current = requestAnimationFrame(loop)
    return () => cancelAnimationFrame(rafRef.current)
  }, [])

  // redesenhar quando algo muda (pausado)
  useEffect(() => {
    if (!playing) {
      syncMedia(playhead, false)
      drawFrame(playhead)
    }
  }, [tl, playhead, playing, useStore.getState().assets])

  // redesenhar quando o cursor muda (pausado)
  useEffect(() => { drawFrame(playhead) }, [playhead])

  const togglePlay = () => {
    const st = useStore.getState()
    const dur = timelineDuration(st.tl)
    if (!st.playing && st.playhead >= dur - 0.01) st.setPlayhead(0)
    st.setPlaying(!st.playing)
  }

  const dur = timelineDuration(tl)
  const [W, H] = ASPECT_SIZES[tl.aspect]

  return (
    <div className="preview-wrap" onPointerDown={(e) => { /* evita selecionar */ }}>
      <div className="preview-stage">
        <canvas ref={canvasRef} className={tl.aspect === '9:16' || tl.aspect === '4:5' ? 'tall' : ''} />
      </div>
      <div className="preview-controls">
        <button className="btn icon" onClick={() => useStore.getState().setPlayhead(0)} title="Início">⏮</button>
        <button className="btn icon primary" onClick={togglePlay} title="Reproduzir/Pausar (Espaço)">
          {playing ? '⏸' : '▶'}
        </button>
        <span className="time">{fmt(playhead)} / {fmt(dur)}</span>
        <span className="res">{W}×{H}</span>
      </div>
    </div>
  )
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
) {
  const size = c.size * (H / 720)
  ctx.save()
  ctx.globalAlpha = Math.max(0, Math.min(1, alpha))
  ctx.translate(0, dy)
  ctx.scale(pop, pop)
  ctx.font = `${c.italic ? 'italic ' : ''}${c.bold ? '700' : '400'} ${size}px ${c.font}, Arial, sans-serif`
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  const lines = c.text.split('\n')
  const cx = c.x * W
  const cy = c.y * H
  const lh = size * 1.25
  const total = lines.length * lh
  lines.forEach((line, i) => {
    const y = cy - total / 2 + lh * (i + 0.5)
    if (c.bg) {
      const w = ctx.measureText(line).width
      const pad = size * 0.45
      ctx.fillStyle = hexA(c.bgColor, c.bgAlpha)
      roundRect(ctx, cx - w / 2 - pad, y - size * 0.75, w + pad * 2, size * 1.5, size * 0.25)
      ctx.fill()
    }
    ctx.shadowColor = 'rgba(0,0,0,0.55)'
    ctx.shadowBlur = size * 0.12
    ctx.fillStyle = c.color
    ctx.fillText(line, cx, y)
  })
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
