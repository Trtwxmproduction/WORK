import { useEffect, useRef, useState } from 'react'
import { useStore } from '../store'
import { VClip, BEAUTY_DEFAULT, Beauty } from '../types'
import { BEAUTY_GROUPS } from './BeautyPanel'

/**
 * Carrossel de slides automáticos — barra por baixo da timeline com as
 * ferramentas de beleza organizadas por páginas (Pele → Cor → Rosto →
 * Maquilhagem). Avança sozinho, pausa quando o utilizador interage, e
 * suporta swipe/setas/pontos. Cada carta aplica um valor sugerido à
 * ferramenta e abre o painel de beleza no slider respetivo.
 */

const AUTO_MS = 4000
const RESUME_MS = 9000

type Tool = { id: keyof Beauty; label: string; hint: string; def: number; icon?: JSX.Element }

export default function BeautyCarousel() {
  const sel = useStore((s) => s.sel)
  const active = useStore((s) => s.beautyActive)
  const scRef = useRef<HTMLDivElement>(null)
  const pauseUntil = useRef(0)
  const [page, setPage] = useState(0)
  const [hover, setHover] = useState(false)

  const clip = sel?.kind === 'video'
    ? (useStore.getState().tl.video.find((c) => c.id === sel.id) as VClip | undefined)
    : undefined
  const bt: Beauty = clip?.beauty || BEAUTY_DEFAULT

  useEffect(() => {
    const iv = setInterval(() => {
      const el = scRef.current
      if (!el || hover || Date.now() < pauseUntil.current) return
      const n = BEAUTY_GROUPS.length
      const w = el.clientWidth || 1
      const cur = Math.round(el.scrollLeft / w)
      const nx = (cur + 1) % n
      el.scrollTo({ left: nx * w, behavior: 'smooth' })
    }, AUTO_MS)
    return () => clearInterval(iv)
  }, [hover])

  const onScroll = () => {
    const el = scRef.current
    if (!el) return
    setPage(Math.min(BEAUTY_GROUPS.length - 1, Math.round(el.scrollLeft / (el.clientWidth || 1))))
  }
  const pause = () => { pauseUntil.current = Date.now() + RESUME_MS }
  const goto = (i: number) => {
    pause()
    const el = scRef.current
    if (el) el.scrollTo({ left: i * (el.clientWidth || 1), behavior: 'smooth' })
  }
  const apply = (t: Tool) => {
    pause()
    const st = useStore.getState()
    st.setBeautyActive(t.id)
    st.setBeautyOpen(true)
    const cl = sel?.kind === 'video' ? st.tl.video.find((c) => c.id === sel.id) : undefined
    if (!cl) { st.setToast('Seleciona um clip de vídeo na timeline para usar a beleza'); return }
    st.snapshot()
    st.patchClip('video', cl.id, { beauty: { ...bt, [t.id]: t.def } }, false)
  }

  return (
    <div className="beauty-carousel" data-testid="beauty-carousel"
      aria-label="Carrossel de ferramentas de beleza" role="region"
      onPointerDown={() => pause()} onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}>
      <div className="beauty-slides" ref={scRef} onScroll={onScroll}>
        {BEAUTY_GROUPS.map((g, gi) => (
          <div key={g.id} className="beauty-page" data-testid={`beauty-page-${g.id}`}>
            <span className="beauty-page-title">{g.label}</span>
            {g.tools.map((t) => (
              <button key={t.id} className={`beauty-card ${active === t.id ? 'active' : ''}`}
                onClick={() => apply(t)} title={t.hint}
                aria-label={`${t.label}: ${t.hint} (valor atual ${Math.round(bt[t.id])})`}
                data-testid={`beauty-card-${t.id}`}>
                {t.icon || <span className="beauty-tool-glyph">{t.label.slice(0, 2)}</span>}
                <span className="beauty-card-name">{t.label}</span>
                <span className="beauty-card-val">{Math.round(bt[t.id])}</span>
              </button>
            ))}
          </div>
        ))}
      </div>
      <div className="beauty-dots">
        <button className="beauty-dot-arrow" onClick={() => goto(Math.max(0, page - 1))}
          aria-label="Página anterior" data-testid="beauty-dot-prev">‹</button>
        {BEAUTY_GROUPS.map((g, i) => (
          <button key={g.id} className={`beauty-dot ${page === i ? 'on' : ''}`} onClick={() => goto(i)}
            aria-label={`Ir para ${g.label}`} data-testid={`beauty-dot-${i}`} />
        ))}
        <button className="beauty-dot-arrow" onClick={() => goto(Math.min(BEAUTY_GROUPS.length - 1, page + 1))}
          aria-label="Página seguinte" data-testid="beauty-dot-next">›</button>
      </div>
    </div>
  )
}
