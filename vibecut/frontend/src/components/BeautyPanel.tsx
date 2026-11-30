import { useEffect, useState } from 'react'
import { useStore } from '../store'
import { VClip, BEAUTY_DEFAULT, Beauty } from '../types'
import { faceTrackerReady } from '../lib/faceTrack'

/**
 * Appearance (face beauty) — Fase 1: retoque WebGL.
 * Coluna de ferramentas à esquerda da timeline, cada uma com uma miniatura
 * SVG original (ilustração própria, sem assets de terceiros) e painel com
 * sliders 0–100 + botão "manter premido" Antes/Depois.
 */

type ToolDef = {
  id: keyof Beauty
  label: string
  hint: string
  def: number
  icon: JSX.Element
}

function Face({ skin, extra }: { skin: string; extra?: JSX.Element }) {
  return (
    <svg viewBox="0 0 48 48" width="40" height="40" aria-hidden="true">
      <defs>
        <radialGradient id={`bg-${skin.replace('#', '')}`} cx="0.5" cy="0.4" r="0.8">
          <stop offset="0" stopColor="#2c3a4d" />
          <stop offset="1" stopColor="#101820" />
        </radialGradient>
      </defs>
      <circle cx="24" cy="24" r="23" fill={`url(#bg-${skin.replace('#', '')})`} />
      <ellipse cx="24" cy="26" rx="10" ry="12.5" fill={skin} />
      <ellipse cx="24" cy="12" rx="9" ry="5" fill="#3d2f26" />
      <ellipse cx="20" cy="24" rx="1.6" ry="1.1" fill="#26313d" />
      <ellipse cx="28" cy="24" rx="1.6" ry="1.1" fill="#26313d" />
      <path d="M21 32 Q24 34 27 32" stroke="#8a5a52" strokeWidth="1.4" fill="none" strokeLinecap="round" />
      {extra}
    </svg>
  )
}

const FACE_TOOLS: { id: keyof Beauty; label: string; hint: string; def: number; icon?: JSX.Element }[] = [
  { id: 'slim', label: 'Fino', hint: 'Afina o rosto de forma natural (máx. ±8%)', def: 30 },
  { id: 'jaw', label: 'Mandíbula', hint: 'Suaviza/define a mandíbula', def: 30 },
  { id: 'eyeSize', label: 'Olhos', hint: 'Aumenta ligeiramente os olhos', def: 25 },
  { id: 'noseW', label: 'Nariz', hint: 'Afinar o nariz', def: 25 },
  { id: 'lipFull', label: 'Boca', hint: 'Aumenta o volume dos lábios', def: 25 },
  { id: 'lipTint', label: 'Tinte', hint: 'Cor suave nos lábios', def: 35 },
  { id: 'blush', label: 'Blush', hint: 'Cor nas maçãs do rosto', def: 30 },
  { id: 'shadow', label: 'Sombra', hint: 'Sombra suave nas pálpebras', def: 30 },
]

const TOOLS: ToolDef[] = [
  {
    id: 'retouch', label: 'Retoque', hint: 'Suaviza a pele mantendo olhos e boca nítidos', def: 40,
    icon: <Face skin="#e8b98f" extra={<g><circle cx="33" cy="14" r="3" fill="#ffffff" opacity="0.9" /><circle cx="37" cy="9" r="1.6" fill="#ffffff" opacity="0.7" /></g>} />,
  },
  {
    id: 'glow', label: 'Brilho', hint: 'Luz suave nos realces (glow)', def: 25,
    icon: <Face skin="#e8b98f" extra={<g stroke="#ffd98a" strokeWidth="1.6" strokeLinecap="round"><line x1="24" y1="4" x2="24" y2="8" /><line x1="10" y1="16" x2="14" y2="18" /><line x1="38" y1="16" x2="34" y2="18" /><line x1="8" y1="30" x2="12" y2="30" /><line x1="40" y1="30" x2="36" y2="30" /></g>} />,
  },
  {
    id: 'sharpen', label: 'Nitidez', hint: 'Mais detalhe e definição na imagem', def: 30,
    icon: (
      <svg viewBox="0 0 48 48" width="40" height="40" aria-hidden="true">
        <circle cx="24" cy="24" r="23" fill="#101820" />
        <path d="M10 34 L22 14 L30 26 L34 20 L40 34 Z" fill="#7fd4a8" />
        <path d="M22 14 L26 20 L24 22 L28 27" stroke="#d9ffe9" strokeWidth="1.6" fill="none" />
      </svg>
    ),
  },
  {
    id: 'brightness', label: 'Luminosidade', hint: 'Clareia ou escurece o clip (50 = neutro)', def: 62,
    icon: (
      <svg viewBox="0 0 48 48" width="40" height="40" aria-hidden="true">
        <circle cx="24" cy="24" r="23" fill="#101820" />
        <circle cx="24" cy="24" r="9" fill="#ffd166" />
        <g stroke="#ffd166" strokeWidth="2" strokeLinecap="round">
          <line x1="24" y1="6" x2="24" y2="11" /><line x1="24" y1="37" x2="24" y2="42" />
          <line x1="6" y1="24" x2="11" y2="24" /><line x1="37" y1="24" x2="42" y2="24" />
          <line x1="11" y1="11" x2="14.5" y2="14.5" /><line x1="37" y1="11" x2="33.5" y2="14.5" />
          <line x1="11" y1="37" x2="14.5" y2="33.5" /><line x1="37" y1="37" x2="33.5" y2="33.5" />
        </g>
      </svg>
    ),
  },
  {
    id: 'contrast', label: 'Contraste', hint: 'Pretos mais fundos e brancos mais limpos (50 = neutro)', def: 58,
    icon: (
      <svg viewBox="0 0 48 48" width="40" height="40" aria-hidden="true">
        <circle cx="24" cy="24" r="23" fill="#101820" />
        <circle cx="24" cy="24" r="13" fill="#f2f5f8" />
        <path d="M24 11 A13 13 0 0 1 24 37 Z" fill="#0b0f14" />
      </svg>
    ),
  },
  {
    id: 'warmth', label: 'Calor', hint: 'Tons quentes (verão) ou frescos (inverno)', def: 35,
    icon: (
      <svg viewBox="0 0 48 48" width="40" height="40" aria-hidden="true">
        <defs>
          <linearGradient id="beauty-warm" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#ff9a5a" />
            <stop offset="1" stopColor="#5ab6ff" />
          </linearGradient>
        </defs>
        <circle cx="24" cy="24" r="23" fill="url(#beauty-warm)" />
        <circle cx="30" cy="18" r="6" fill="#ffe3b0" />
        <path d="M8 34 Q16 28 24 33 T40 32" stroke="#ffffff" strokeWidth="2" fill="none" opacity="0.7" />
      </svg>
    ),
  },
]

/** Grupos para o carrossel de slides automáticos (barra de baixo da timeline). */
export const BEAUTY_GROUPS = [
  { id: 'pele', label: 'Pele', tools: TOOLS.filter((t) => ['retouch', 'glow', 'sharpen'].includes(t.id)) },
  { id: 'cor', label: 'Cor', tools: TOOLS.filter((t) => ['brightness', 'contrast', 'warmth'].includes(t.id)) },
  { id: 'rosto', label: 'Rosto', tools: FACE_TOOLS.slice(0, 5) },
  { id: 'maq', label: 'Maquilhagem', tools: FACE_TOOLS.slice(5) },
]

export default function BeautyPanel() {
  const sel = useStore((s) => s.sel)
  const compare = useStore((s) => s.beautyCompare)
  const open = useStore((s) => s.beautyOpen)
  const active = useStore((s) => s.beautyActive)
  const [tracker, setTracker] = useState<'loading' | 'ok' | 'fail'>('loading')
  useEffect(() => {
    faceTrackerReady().then((ok) => setTracker(ok ? 'ok' : 'fail'))
  }, [])

  const clip = sel?.kind === 'video'
    ? (useStore.getState().tl.video.find((c) => c.id === sel.id) as VClip | undefined)
    : undefined
  const bt: Beauty = clip?.beauty || BEAUTY_DEFAULT

  const setB = (k: keyof Beauty, v: number, commit = true) => {
    if (!clip) return
    useStore.getState().patchClip('video', clip.id, { beauty: { ...bt, [k]: v } }, commit)
  }

  const pickTool = (t: { id: keyof Beauty; label: string; hint: string; def: number }) => {
    useStore.getState().setBeautyActive(t.id)
    useStore.getState().setBeautyOpen(true)
    if (clip) setB(t.id, t.def)
  }

  return (
    <div className="beauty-rail" data-testid="beauty-rail"
      aria-label="Ferramentas de beleza para retrato">
      <span className="beauty-rail-title">Beleza</span>
      {TOOLS.map((t) => (
        <button key={t.id} className={`beauty-tool ${active === t.id ? 'active' : ''}`}
          onClick={() => pickTool(t)} title={t.hint}
          aria-label={`${t.label}: ${t.hint}`} data-testid={`beauty-tool-${t.id}`}>
          {t.icon}
          <span>{t.label}</span>
        </button>
      ))}
      <span className="beauty-rail-title" style={{ marginTop: 4 }}>Rosto</span>
      {FACE_TOOLS.map((t) => (
        <button key={t.id} className={`beauty-tool ${active === t.id ? 'active' : ''}`}
          onClick={() => pickTool(t)} title={t.hint}
          aria-label={`${t.label}: ${t.hint}`} data-testid={`beauty-tool-${t.id}`}>
          <span className="beauty-tool-glyph">{t.label.slice(0, 2)}</span>
          <span>{t.label}</span>
        </button>
      ))}

      {open && (
        <div className="beauty-panel" data-testid="beauty-panel" role="group"
          aria-label="Ajustes de beleza do clip selecionado">
          <div className="beauty-panel-head">
            <b>✨ Beleza</b>
            <button className="btn icon" onClick={() => useStore.getState().setBeautyOpen(false)} title="Fechar"
              aria-label="Fechar painel de beleza" data-testid="beauty-close">✕</button>
          </div>
          {!clip && <p className="hint">Seleciona um clip de vídeo na timeline para aplicar a beleza.</p>}
          {clip && (
            <>
              {TOOLS.map((t) => (
                <label key={t.id} className="beauty-row">
                  <span>{t.label}: {Math.round(bt[t.id])}</span>
                  <input type="range" min={0} max={100} step={1} value={bt[t.id]}
                    onPointerDown={() => useStore.getState().snapshot()}
                    onChange={(e) => setB(t.id, +e.target.value, false)}
                    aria-label={`${t.label} (0 a 100)`} data-testid={`beauty-${t.id}`} />
                </label>
              ))}
              <h4 className="beauty-group">Rosto (deteção local, até 3 rostos)</h4>
              {FACE_TOOLS.slice(0, 5).map((t) => (
                <label key={t.id} className="beauty-row">
                  <span>{t.label}: {Math.round(bt[t.id])}</span>
                  <input type="range" min={0} max={100} step={1} value={bt[t.id]}
                    onPointerDown={() => useStore.getState().snapshot()}
                    onChange={(e) => setB(t.id, +e.target.value, false)}
                    aria-label={`${t.label} (0 a 100)`} data-testid={`beauty-${t.id}`} />
                </label>
              ))}
              <h4 className="beauty-group">Maquilhagem</h4>
              {FACE_TOOLS.slice(5).map((t) => (
                <label key={t.id} className="beauty-row">
                  <span>{t.label}: {Math.round(bt[t.id])}</span>
                  <input type="range" min={0} max={100} step={1} value={bt[t.id]}
                    onPointerDown={() => useStore.getState().snapshot()}
                    onChange={(e) => setB(t.id, +e.target.value, false)}
                    aria-label={`${t.label} (0 a 100)`} data-testid={`beauty-${t.id}`} />
                </label>
              ))}
              <p className="hint" data-testid="beauty-tracker" role="status">
                {tracker === 'ok' ? '😊 Deteção de rostos ativa (até 3 rostos)'
                  : tracker === 'loading' ? 'A carregar deteção de rostos…'
                  : 'Deteção indisponível — pele usa máscara por tom, sem remodelação.'}
              </p>
              <div className="btnrow">
                <button className="btn"
                  data-testid="beauty-compare"
                  aria-label="Comparar antes e depois (manter premido)"
                  onPointerDown={() => useStore.getState().setBeautyCompare(true)}
                  onPointerUp={() => useStore.getState().setBeautyCompare(false)}
                  onPointerLeave={() => useStore.getState().setBeautyCompare(false)}
                >👁 Antes/Depois</button>
                <button className="btn" data-testid="beauty-reset" aria-label="Repor beleza"
                  onClick={() => {
                    useStore.getState().snapshot()
                    useStore.getState().patchClip('video', clip.id, { beauty: { ...BEAUTY_DEFAULT } }, false)
                  }}>
                  Repor
                </button>
              </div>
              <p className="hint">{TOOLS.find((t) => t.id === active)?.hint || 'Arrasta os sliders para ajustar.'}</p>
            </>
          )}
        </div>
      )}
    </div>
  )
}
