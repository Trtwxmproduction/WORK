import { useState } from 'react'
import { useStore } from '../store'
import { FASHION_TPLS, FASHION_CATS, FashionCat } from '../fashionTemplates'

/**
 * Modal dos Templates Editoriais 9:16 — 50 motion graphics de moda,
 * aplicáveis com um toque. Responsivo (telemóvel/tablet/desktop).
 */
export default function FashionModal({ onClose }: { onClose: () => void }) {
  const [cat, setCat] = useState<FashionCat>('titulos')
  const [log, setLog] = useState<string[]>([])
  const [applied, setApplied] = useState<string | null>(null)

  const list = FASHION_TPLS.filter((t) => t.cat === cat)

  const apply = (id: string) => {
    const tpl = FASHION_TPLS.find((t) => t.id === id)
    if (!tpl) return
    useStore.getState().snapshot()
    const changes = tpl.apply()
    setApplied(id)
    setLog(changes)
    useStore.getState().setToast(`✦ ${tpl.name} aplicado`)
  }

  return (
    <div className="modal-back" onClick={onClose}>
      <div className="modal fashion" onClick={(e) => e.stopPropagation()}
        role="dialog" aria-label="Templates editoriais 9:16" data-testid="fashion-modal">
        <h3>✦ Templates Editoriais <span className="fashion-tag">9:16 moda</span></h3>
        <p className="hint">50 motion graphics originais: aplicam-se na posição do cursor com undo. As transições usam o clip de vídeo selecionado (ou o último).</p>

        <div className="btnrow wrap" role="tablist" aria-label="Categorias de templates">
          {FASHION_CATS.map(([id, label]) => (
            <button key={id} role="tab" aria-selected={cat === id}
              className={`btn tiny ${cat === id ? 'active' : ''}`}
              onClick={() => setCat(id)} data-testid={`fashion-cat-${id}`}>
              {label}
            </button>
          ))}
        </div>

        <div className="fashion-grid" data-testid="fashion-grid">
          {list.map((t) => (
            <button key={t.id} className={`fashion-card ${applied === t.id ? 'active' : ''}`}
              onClick={() => apply(t.id)} data-testid={`fashion-tpl-${t.n}`}
              aria-label={`Aplicar template ${t.n}: ${t.name}`}>
              <span className="fashion-num">{String(t.n).padStart(2, '0')}</span>
              <span className="fashion-name">{t.name}</span>
              <span className="fashion-desc">{t.desc}</span>
            </button>
          ))}
        </div>

        {log.length > 0 && (
          <div className="ai-changes" data-testid="fashion-log">
            {log.map((c, i) => <p key={i}>• {c}</p>)}
          </div>
        )}

        <div className="btnrow end">
          <span className="hint">Se necessário, aumenta a timeline para ver os novos clips.</span>
          <button className="btn" onClick={onClose}>Fechar</button>
        </div>
        <button className="btn close" onClick={onClose} aria-label="Fechar templates editoriais">✕</button>
      </div>
    </div>
  )
}
