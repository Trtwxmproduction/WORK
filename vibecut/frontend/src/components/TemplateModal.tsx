import { useEffect, useState } from 'react'
import { useStore } from '../store'
import { api } from '../api'

type Tpl = { id: string; emoji: string; name: string; desc: string; fields: string[] }

/** Modal dos Templates Inteligentes — escolhes assets + parâmetros e a IA monta a timeline. */
export default function TemplateModal({ onClose }: { onClose: () => void }) {
  const assets = useStore((s) => s.assets)
  const [tpls, setTpls] = useState<Tpl[]>([])
  const [sel, setSel] = useState<string | null>(null)
  const [picked, setPicked] = useState<string[]>([])
  const [title, setTitle] = useState('')
  const [tagline, setTagline] = useState('')
  const [cta, setCta] = useState('')
  const [rooms, setRooms] = useState('')
  const [musicId, setMusicId] = useState('')
  const [changes, setChanges] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  useEffect(() => { api.listTemplates().then(setTpls).catch(() => {}) }, [])

  const cur = tpls.find((t) => t.id === sel)
  const medias = assets.filter((a) => a.type !== 'audio')
  const musics = assets.filter((a) => a.type === 'audio')

  const toggle = (id: string) =>
    setPicked((p) => p.includes(id) ? p.filter((x) => x !== id) : [...p, id])

  const apply = async () => {
    if (!sel) return
    setBusy(true); setErr(''); setChanges([])
    try {
      const r = await api.applyTemplate(sel, picked, {
        title, tagline, cta, musicAssetId: musicId || undefined,
        rooms: rooms.split(',').map((s) => s.trim()).filter(Boolean),
      })
      useStore.getState().snapshot()
      useStore.getState().loadTimeline(r.timeline)
      setChanges(r.changes)
    } catch (e: any) {
      setErr(e.message || String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="modal-back" onClick={onClose}>
      <div className="modal ai" onClick={(e) => e.stopPropagation()}>
        <h3>🪄 Templates Inteligentes</h3>
        <p className="hint">Pequenos realizadores: escolhe a mídia e o template monta a história na timeline (com undo).</p>

        <div className="btnrow wrap">
          {tpls.map((t) => (
            <button key={t.id} className={`btn tiny ${sel === t.id ? 'active' : ''}`}
              onClick={() => { setSel(t.id); setChanges([]) }}>
              {t.emoji} {t.name}
            </button>
          ))}
        </div>
        {cur && <p className="hint">{cur.desc}</p>}

        <h4 className="sfx-title">Mídia a usar ({picked.length} selecionados)</h4>
        <div className="btnrow wrap">
          {medias.map((a) => (
            <button key={a.id} className={`btn tiny ${picked.includes(a.id) ? 'active' : ''}`}
              onClick={() => toggle(a.id)} title={a.name}>
              {a.type === 'image' ? '🖼' : '🎬'} {a.name.slice(0, 18)}
            </button>
          ))}
          {!medias.length && <p className="hint">Importa fotos/vídeos primeiro.</p>}
        </div>

        {cur && (
          <>
            <label className="field"><span>Título {cur.id === 'product_cinema' ? '(nome do produto)' : ''}</span>
              <input value={title} onChange={(e) => setTitle(e.target.value)}
                placeholder={cur.id === 'product_cinema' ? 'ex: Fone X Pro' : cur.id === 'property_film' ? 'ex: Apartamento em Lisboa' : 'ex: Férias no Algarve'} />
            </label>
            {cur.id === 'product_cinema' && (
              <label className="field"><span>Tagline (opcional)</span>
                <input value={tagline} onChange={(e) => setTagline(e.target.value)}
                  placeholder="ex: O som que leva contigo" />
              </label>
            )}
            {cur.id === 'property_film' && (
              <label className="field"><span>Divisões (por ordem, separadas por vírgula)</span>
                <input value={rooms} onChange={(e) => setRooms(e.target.value)}
                  placeholder="ex: Sala, Cozinha, Quarto, Terraço" />
              </label>
            )}
            <label className="field"><span>Chamada à ação final</span>
              <input value={cta} onChange={(e) => setCta(e.target.value)}
                placeholder="ex: Encomenda já! / Agenda a visita 💙" />
            </label>
            {musics.length > 0 && (
              <label className="field"><span>Música de fundo (opcional)</span>
                <select value={musicId} onChange={(e) => setMusicId(e.target.value)}>
                  <option value="">— Nenhuma —</option>
                  {musics.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
                </select>
              </label>
            )}
            <div className="btnrow end">
              <button className="btn" onClick={onClose}>Fechar</button>
              <button className="btn primary" disabled={busy || !sel || !picked.length}
                onClick={apply}>
                {busy ? 'A montar…' : '🪄 Criar timeline'}
              </button>
            </div>
          </>
        )}

        {err && <pre className="error">{err}</pre>}
        {changes.length > 0 && (
          <div className="ai-changes">
            {changes.map((c, i) => <p key={i}>• {c}</p>)}
          </div>
        )}
        <button className="btn close" onClick={onClose}>✕</button>
      </div>
    </div>
  )
}
