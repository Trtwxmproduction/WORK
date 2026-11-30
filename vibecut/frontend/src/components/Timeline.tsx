import { useEffect, useRef, useState } from 'react'
import { useStore } from '../store'
import { api, downloadText } from '../api'
import { Asset, Clip, fmtTime, timelineDuration, transDur, videoLayout } from '../types'
import BeautyPanel from './BeautyPanel'
import BeautyCarousel from './BeautyCarousel'

const LANE_H = { video: 64, audio: 46, text: 36, overlay: 56 }
const RULER_H = 22

export default function Timeline() {
  const tl = useStore((s) => s.tl)
  const zoom = useStore((s) => s.zoom)
  const playhead = useStore((s) => s.playhead)
  const sel = useStore((s) => s.sel)
  const playing = useStore((s) => s.playing)
  const trackRef = useRef<HTMLDivElement>(null)
  const [drag, setDrag] = useState<string>('')

  const dur = Math.max(timelineDuration(tl), 10)
  const width = (dur + 8) * zoom
  const lay = videoLayout(tl.video)

  const tFromX = (clientX: number) => {
    const r = trackRef.current!.getBoundingClientRect()
    return Math.max(0, (clientX - r.left + trackRef.current!.scrollLeft) / zoom)
  }

  // ---------- acompanhar a agulha na janela visível (estilo Premiere) ----------
  useEffect(() => {
    if (!playing) return
    const sc = trackRef.current
    if (!sc) return
    const x = playhead * zoom
    if (x < sc.scrollLeft + 30 || x > sc.scrollLeft + sc.clientWidth - 60) {
      sc.scrollLeft = Math.max(0, x - sc.clientWidth * 0.35)
    }
  }, [playhead, playing, zoom])

  // ---------- mover/trim (Pointer Events — rato e toque) ----------
  const startDrag = (
    e: React.PointerEvent,
    mode: 'move' | 'l' | 'r',
    kind: Clip['kind'],
    id: string,
  ) => {
    e.stopPropagation()
    ;(e.target as HTMLElement).setPointerCapture?.(e.pointerId)
    const st = useStore.getState()
    st.setSel({ kind, id })
    const clip = findClip(st.tl, kind, id)
    if (!clip) return
    const t0 = tFromX(e.clientX)
    const orig = JSON.parse(JSON.stringify(clip))
    st.snapshot()
    let moved = false

    const onMove = (ev: PointerEvent) => {
      const t = tFromX(ev.clientX)
      const d = t - t0
      if (Math.abs(d) > 0.02) moved = true
      if (!moved) return
      const s = useStore.getState()
      if (kind === 'video') {
        const i = s.tl.video.findIndex((c) => c.id === id)
        if (i < 0) return
        const c = { ...s.tl.video[i] }
        const asset = s.assets.find((a) => a.id === c.assetId)
        if (mode === 'move') {
          // reordenar na trilha principal (arrastar sobre o centro de outro clip)
          const starts = layOfStarts(s.tl.video)
          let target = s.tl.video.length - 1
          for (let k = 0; k < s.tl.video.length; k++) {
            if (t < starts[k] + s.tl.video[k].dur / 2) { target = k; break }
          }
          const cur = s.tl.video.findIndex((c) => c.id === id)
          if (cur >= 0 && target !== cur) {
            const v = [...s.tl.video]
            const [it] = v.splice(cur, 1)
            v.splice(target, 0, it)
            useStore.setState({ tl: { ...s.tl, video: v } })
          }
        } else if (mode === 'l') {
          const nd = Math.max(0.2, orig.dur - d)
          const nIn = Math.max(0, orig.srcIn + d * orig.speed)
          const maxDur = asset && asset.type !== 'image' ? asset.duration - nIn : 9999
          useStore.getState().patchClip('video', id, { dur: Math.min(nd, maxDur), srcIn: nIn }, false)
        } else {
          const nd = Math.max(0.2, orig.dur + d)
          const maxDur = asset && asset.type !== 'image' ? asset.duration - orig.srcIn : 9999
          useStore.getState().patchClip('video', id, { dur: Math.min(nd, maxDur) }, false)
        }
      } else {
        const list = kind === 'audio' ? 'audio' : kind === 'overlay' ? 'overlay' : 'text'
        const arr = [...(s.tl as any)[list]] as any[]
        const i = arr.findIndex((c) => c.id === id)
        if (i < 0) return
        const c = { ...arr[i] }
        const asset = s.assets.find((a) => a.id === c.assetId)
        if (mode === 'move') {
          c.start = Math.max(0, orig.start + d)
        } else if (mode === 'l') {
          const nd = Math.max(0.2, orig.dur - d)
          const ns = Math.max(0, orig.start + d)
          const nIn = Math.max(0, orig.srcIn + d * (orig.speed || 1))
          const maxShift = asset && asset.type !== 'image' ? asset.duration - orig.srcIn : 9999
          c.dur = Math.min(nd, maxShift, orig.start + orig.dur)
          c.start = ns
          c.srcIn = nIn
        } else {
          const nd = Math.max(0.2, orig.dur + d)
          const maxDur = asset && asset.type !== 'image' ? asset.duration - orig.srcIn : 9999
          c.dur = Math.min(nd, maxDur)
        }
        arr[i] = c
        useStore.setState({ tl: { ...s.tl, [list]: arr } as any })
      }
    }
    const onUp = () => {
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', onUp)
      setDrag('')
    }
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', onUp)
    setDrag(id)
  }

  // ---------- soltar mídia da biblioteca ----------
  const onDropTrack = (e: React.DragEvent, kind: 'video' | 'audio' | 'overlay') => {
    e.preventDefault()
    try {
      const data = JSON.parse(e.dataTransfer.getData('text/plain'))
      const st = useStore.getState()
      const asset = st.assets.find((a) => a.id === data.assetId)
      if (!asset) return
      if (kind === 'video' && asset.type !== 'audio') st.addVideoClip(asset)
      if (kind === 'audio' && asset.type !== 'video') st.addAudioClip(asset)
      if (kind === 'overlay' && asset.type !== 'audio') st.addOverlayClip(asset)
    } catch { /* ignora */ }
  }

  const seek = (e: React.PointerEvent) => {
    if ((e.target as HTMLElement).closest('.clip')) return
    useStore.getState().setPlayhead(tFromX(e.clientX))
  }

  // régua
  const step = zoom > 120 ? 0.5 : zoom > 50 ? 1 : zoom > 24 ? 2 : 5
  const ticks: number[] = []
  for (let t = 0; t <= dur + 8; t += step) ticks.push(t)

  const clipLeft = (kind: 'video' | 'audio' | 'text', i: number, c: any) => {
    if (kind === 'video') return lay.start[i] * zoom
    return c.start * zoom
  }

  const zoomFit = () => {
    const sc = trackRef.current
    const avail = (sc ? sc.clientWidth : 800) - 180
    const tot = Math.max(timelineDuration(tl), 2)
    useStore.getState().setZoom(avail / tot)
  }

  return (
    <div className="timeline" data-testid="timeline" aria-label="Linha do tempo com trilhas de vídeo, áudio, texto e sobreposição">
      <div className="tl-toolbar">
        <button className="btn" onClick={() => useStore.getState().splitAt()} title="Dividir (S)"
          aria-label="Dividir clip selecionado" data-testid="btn-split">✂ Dividir</button>
        <button
          className="btn"
          onClick={() => sel && useStore.getState().duplicateClip(sel.kind, sel.id)}
          title="Duplicar (D)"
          aria-label="Duplicar clip selecionado" data-testid="btn-duplicate"
        >⧉</button>
        <button
          className="btn danger"
          onClick={() => sel && useStore.getState().removeClip(sel.kind, sel.id)}
          title="Apagar (Del)"
          aria-label="Apagar clip selecionado" data-testid="btn-delete"
        >🗑</button>
        <span className="sep" />
        <button className="btn" onClick={() => useStore.getState().undo()} title="Desfazer (Ctrl+Z)"
          aria-label="Desfazer" data-testid="btn-undo">↶</button>
        <button className="btn" onClick={() => useStore.getState().redo()} title="Refazer (Ctrl+Y)"
          aria-label="Refazer" data-testid="btn-redo">↷</button>
        <span className="sep" />
        <label className="zoom">🔍
          <input
            type="range" min={16} max={240} value={zoom}
            onChange={(e) => useStore.getState().setZoom(+e.target.value)}
            aria-label="Zoom da linha do tempo" data-testid="zoom-range"
          />
        </label>
        <button className="btn tiny" onClick={zoomFit} title="Ajustar à janela"
          aria-label="Ajustar zoom à janela" data-testid="btn-zoom-fit">⤢ Ajustar</button>
        <span className="sep" />
        <button className="btn" onClick={() => useStore.getState().addTextClip({
          text: 'O teu título', size: 84, color: '#ffffff', bg: false, bold: true,
          font: 'SF Pro Display', y: 0.42, animIn: 'pop', animOut: 'fade',
          fadeIn: 0.5, fadeOut: 0.5, start: Math.round(useStore.getState().playhead * 10) / 10,
        })} title="Adicionar título animado estilo Apple" aria-label="Adicionar título animado"
          data-testid="btn-add-title">🅰 Título</button>
        <button className="btn" onClick={() => useStore.getState().addTextClip({
          text: 'Legenda', size: 46, color: '#ffffff', bg: true, glass: true,
          bgColor: '#1c1c1e', bgAlpha: 0.28, bgRadius: 16,
          borderColor: '#ffffff', borderAlpha: 0.45, bold: false,
          font: 'SF Pro Display', y: 0.85, animIn: 'pop', animOut: 'fade',
          fadeIn: 0.3, fadeOut: 0.3, start: Math.round(useStore.getState().playhead * 10) / 10,
        })} title="Adicionar legenda em Liquid Glass (vidro fosco Apple)"
          aria-label="Adicionar legenda Liquid Glass" data-testid="btn-add-glass">🫧 Liquid Glass</button>
        <button className="btn" data-testid="btn-srt-export"
          onClick={async () => {
            try {
              const srt = await api.subtitlesSrt()
              downloadText(srt, 'legendas.srt', 'application/x-subrip')
              useStore.getState().setToast('legendas.srt descarregado')
            } catch (e: any) { useStore.getState().setToast('Erro SRT: ' + (e.message || e)) }
          }}
          title="Exportar legendas da trilha de texto em SRT" aria-label="Exportar legendas SRT">⬇ SRT</button>
        <label className="btn" data-testid="btn-srt-import" title="Importar legendas de ficheiro SRT ou VTT"
          aria-label="Importar legendas SRT ou VTT" style={{ cursor: 'pointer' }}>
          ⬆ SRT
          <input type="file" accept=".srt,.vtt,text/plain" style={{ display: 'none' }}
            aria-label="Escolher ficheiro SRT ou VTT para importar"
            onChange={async (e) => {
              const f = e.target.files?.[0]
              e.target.value = ''
              if (!f) return
              try {
                const r = await api.subtitlesImport(await f.text())
                useStore.getState().setToast(`${r.imported} legendas importadas`)
              } catch (err: any) { useStore.getState().setToast('Erro SRT: ' + (err.message || err)) }
            }} />
        </label>
        {sel && <SelInfo sel={sel} />}
      </div>

      <div className="tl-body">
        <BeautyPanel />
        <div className="tl-heads">
          <div className="thead ruler-head" style={{ height: RULER_H }} />
          <div className="thead role-video" style={{ height: LANE_H.video }}><span className="tk">V1</span> 🎬 Vídeo</div>
          <div className="thead role-audio" style={{ height: LANE_H.audio }}><span className="tk">A1</span> 🎵 Áudio</div>
          <div className="thead role-text" style={{ height: LANE_H.text }}><span className="tk">T1</span> 🔤 Texto</div>
          <div className="thead role-overlay" style={{ height: LANE_H.overlay }}><span className="tk">V2</span> 📌 Sobreposição</div>
        </div>

        <div className="tl-scroll" ref={trackRef} onPointerDown={seek}>
        <div className="tl-inner" style={{ width }}>
          <div className="ruler" style={{ width }}>
            {ticks.map((t) => (
              <div key={t} className={`tick ${Math.round(t) % 5 === 0 ? 'major' : ''}`} style={{ left: t * zoom }}>
                <span>{fmtTime(t).slice(0, 5)}</span>
              </div>
            ))}
          </div>

          {/* trilha de vídeo */}
          <div className="lane video" style={{ height: LANE_H.video }}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => onDropTrack(e, 'video')}>
            {tl.video.map((c, i) => {
              const asset = useStore.getState().assets.find((a) => a.id === c.assetId)
              const td = transDur(tl.video, i)
              const streams = asset ? (asset.hasVideo && asset.hasAudio ? 'V+A' : asset.hasVideo ? 'V' : 'A') : ''
              return (
                <div
                  key={c.id}
                  className={`clip video ${sel?.id === c.id ? 'selected' : ''}`}
                  style={{ left: clipLeft('video', i, c), width: Math.max(12, c.dur * zoom) }}
                  onPointerDown={(e) => startDrag(e, 'move', 'video', c.id)}
                  role="button" tabIndex={0}
                  aria-label={`Clip de vídeo ${i + 1}, ${asset?.name || 'sem nome'}, início ${lay.start[i].toFixed(1)} segundos, duração ${c.dur.toFixed(1)} segundos${asset && !asset.hasAudio ? ', sem áudio' : ''}`}
                  data-testid={`clip-video-${c.id}`}
                  aria-selected={sel?.id === c.id}
                >
                  {asset?.thumb && <div className="film" style={{ backgroundImage: `url(${asset.thumb})` }} />}
                  <div className="shade" />
                  <div className="handle l" onPointerDown={(e) => startDrag(e, 'l', 'video', c.id)} aria-hidden="true" />
                  <span className="clip-name">{asset?.name || 'vídeo'}</span>
                  {streams && <span className="stream-badge" data-testid={`clip-streams-${c.id}`}>{streams}</span>}
                  {td > 0 && <span className="trans-badge" title={`Transição ${c.transition.type} ${c.transition.dur}s`}>⇋{td.toFixed(1)}s</span>}
                  <div className="handle r" onPointerDown={(e) => startDrag(e, 'r', 'video', c.id)} />
                </div>
              )
            })}
          </div>

          {/* trilha de áudio */}
          <div className="lane audio" style={{ height: LANE_H.audio }}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => onDropTrack(e, 'audio')}>
            {tl.audio.map((c) => {
              const asset = useStore.getState().assets.find((a) => a.id === c.assetId)
              return (
                <div
                  key={c.id}
                  className={`clip audio ${sel?.id === c.id ? 'selected' : ''}`}
                  style={{ left: c.start * zoom, width: Math.max(12, c.dur * zoom) }}
                  onPointerDown={(e) => startDrag(e, 'move', 'audio', c.id)}
                  role="button" tabIndex={0} aria-selected={sel?.id === c.id}
                  aria-label={`Clip de áudio, ${asset?.name || 'sem nome'}, início ${c.start.toFixed(1)} segundos, duração ${c.dur.toFixed(1)} segundos`}
                  data-testid={`clip-audio-${c.id}`}
                >
                  <div className="handle l" onPointerDown={(e) => startDrag(e, 'l', 'audio', c.id)} />
                  <span className="clip-name">🎵 {asset?.name || 'áudio'}</span>
                  <span className="stream-badge" data-testid={`clip-streams-${c.id}`}>A</span>
                  <div className="handle r" onPointerDown={(e) => startDrag(e, 'r', 'audio', c.id)} />
                </div>
              )
            })}
          </div>

          {/* trilha de texto */}
          <div className="lane text" style={{ height: LANE_H.text }}>
            {tl.text.map((c) => (
              <div
                key={c.id}
                className={`clip text ${sel?.id === c.id ? 'selected' : ''}`}
                style={{ left: c.start * zoom, width: Math.max(12, c.dur * zoom) }}
                onPointerDown={(e) => startDrag(e, 'move', 'text', c.id)}
                role="button" tabIndex={0} aria-selected={sel?.id === c.id}
                aria-label={`Clip de texto: ${c.text.split('\n')[0] || 'vazio'}, início ${c.start.toFixed(1)} segundos, duração ${c.dur.toFixed(1)} segundos`}
                data-testid={`clip-text-${c.id}`}
              >
                <div className="handle l" onPointerDown={(e) => startDrag(e, 'l', 'text', c.id)} />
                <span className="clip-name">{c.text.split('\n')[0] || 'texto'}</span>
                <div className="handle r" onPointerDown={(e) => startDrag(e, 'r', 'text', c.id)} />
              </div>
            ))}
          </div>

          {/* trilha de sobreposição (V2) — PiP, green screen, imagens */}
          <div className="lane overlay" style={{ height: LANE_H.overlay }}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => onDropTrack(e, 'overlay')}>
            {tl.overlay.map((c) => {
              const asset = useStore.getState().assets.find((a) => a.id === c.assetId)
              return (
                <div
                  key={c.id}
                  className={`clip overlay ${sel?.id === c.id ? 'selected' : ''}`}
                  style={{ left: c.start * zoom, width: Math.max(12, c.dur * zoom) }}
                  onPointerDown={(e) => startDrag(e, 'move', 'overlay', c.id)}
                  role="button" tabIndex={0} aria-selected={sel?.id === c.id}
                  aria-label={`Sobreposição ${asset?.name || 'sem nome'}, início ${c.start.toFixed(1)} segundos, duração ${c.dur.toFixed(1)} segundos${c.chroma ? ', croma key ativo' : ''}`}
                  data-testid={`clip-overlay-${c.id}`}
                >
                  {asset?.thumb && <div className="film" style={{ backgroundImage: `url(${asset.thumb})` }} />}
                  <div className="shade" />
                  <div className="handle l" onPointerDown={(e) => startDrag(e, 'l', 'overlay', c.id)} />
                  <span className="clip-name">📌 {asset?.name || 'sobreposição'}</span>
                  {c.chroma && <span className="stream-badge" data-testid={`clip-chroma-${c.id}`}>croma</span>}
                  <div className="handle r" onPointerDown={(e) => startDrag(e, 'r', 'overlay', c.id)} />
                </div>
              )
            })}
          </div>

          <div className="playhead" style={{ left: playhead * zoom }}
            role="slider" aria-label="Posição do cursor na linha do tempo"
            aria-valuenow={Math.round(playhead * 100) / 100} aria-valuemin={0}
            aria-valuemax={Math.round(dur * 100) / 100} data-testid="playhead">
            <span className="ph-time">{fmtTime(playhead).slice(0, 5)}</span>
          </div>
          </div>
        </div>
      </div>
      <BeautyCarousel />
    </div>
  )
}

function findClip(tl: any, kind: string, id: string): Clip | undefined {
  const key = kind === 'video' ? 'video' : kind === 'audio' ? 'audio' : kind === 'overlay' ? 'overlay' : 'text'
  return (tl[key] as any[]).find((c) => c.id === id)
}

/** Painel de informação do clip selecionado (estilo Final Cut, para AT e automação). */
function SelInfo({ sel: s0 }: { sel: NonNullable<import('../types').Selection> }) {
  const tl = useStore((s) => s.tl)
  const assets = useStore((s) => s.assets)
  const sel = s0
  const c = findClip(tl, sel.kind, sel.id) as any
  if (!c) return null
  const asset = assets.find((a) => a.id === c.assetId)
  const label = sel.kind === 'video' ? '🎥 Vídeo'
    : sel.kind === 'audio' ? '🎵 Áudio'
    : sel.kind === 'overlay' ? '📌 Sobreposição' : '💬 Texto'
  const streams = asset ? (asset.hasVideo && asset.hasAudio ? 'V+A' : asset.hasVideo ? 'V' : 'A') : ''
  const parts = [
    `início ${Number(c.start ?? 0).toFixed(2)}s`,
    `dur ${Number(c.dur).toFixed(2)}s`,
    ...(sel.kind === 'video' ? [`src ${Number(c.srcIn ?? 0).toFixed(2)}s`, streams] : []),
    ...(sel.kind === 'overlay' ? [`escala ${(Number(c.scale) * 100).toFixed(0)}%`,
      c.chroma ? `croma ${c.chroma.color}` : '', c.muted ? 'som desligado' : ''] : []),
    ...(sel.kind === 'text' ? [`fonte ${c.font}`, `anim ${c.animIn}/${c.animOut}`, c.glass ? 'liquid glass' : ''] : []),
  ].filter(Boolean)
  return (
    <span className="tl-info" data-testid="tl-info" role="status"
      aria-label={`Clip selecionado: ${label}. ${parts.join(', ')}`}>
      <b>{label}</b> {parts.join(' · ')}
    </span>
  )
}

function layOfStarts(video: any[]): number[] {
  const starts: number[] = []
  let acc = 0
  video.forEach((c, i) => {
    starts.push(acc)
    const nx = video[i + 1]
    const td = c.transition && c.transition.type !== 'none' && nx
      ? Math.min(c.transition.dur, c.dur / 2, nx.dur / 2) : 0
    acc += c.dur - td
  })
  return starts
}
