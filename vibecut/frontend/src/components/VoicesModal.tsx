import { useState } from 'react'
import { api } from '../api'
import { useStore } from '../store'
import { Asset } from '../types'

type Voice = { id: string; name: string; desc: string; gender: string; age: string }

const LANGS: [string, string][] = [
  ['', 'Manter português (PT)'],
  ['en', 'Inglês'], ['es', 'Espanhol'], ['fr', 'Francês'], ['de', 'Alemão'],
  ['it', 'Italiano'], ['nl', 'Neerlandês'],
]

/** Modal de narração: personagens com foto, texto e tradução. */
export default function VoicesModal({ onClose }: { onClose: () => void }) {
  const voices = useStore((s) => s.voices)
  const [sel, setSel] = useState<string>('joao')
  const [text, setText] = useState('')
  const [to, setTo] = useState('')
  const [busy, setBusy] = useState(false)
  const setToast = useStore((s) => s.setToast)
  const loadAssets = useStore((s) => s.loadAssets)

  const generate = async () => {
    if (!text.trim()) { setToast('Escreve o texto da narração'); return }
    setBusy(true)
    try {
      const r = await api.narrateVoice({
        text, voiceId: sel, translateTo: to || null, addToProject: true,
      })
      await loadAssets()
      const a = r.asset as unknown as Asset
      const st = useStore.getState()
      const full = st.assets.find((x) => x.id === a.id) || a
      if (full.type === 'audio') st.addAudioClip(full)
      setToast(`Narração gerada (${r.duration.toFixed(1)}s)` +
        (r.translated ? ' — texto traduzido' : ''))
      onClose()
    } catch (e: any) {
      setToast('Erro na narração: ' + (e?.message || e))
    } finally {
      setBusy(false)
    }
  }

  const chosen = voices.find((v) => v.id === sel)

  return (
    <div className="modal-back" onClick={onClose} role="dialog" aria-label="Narração com vozes">
      <div className="modal" onClick={(e) => e.stopPropagation()} data-testid="voices-modal">
        <div className="modal-head">
          <h2>🗣 Narração — vozes PT-PT</h2>
          <button className="btn icon" onClick={onClose} aria-label="Fechar" data-testid="voices-close">✕</button>
        </div>
        <p className="hint">Escolhe a personagem (6 vozes de Portugal: homem/mulher, adulto/jovem/criança).
          Opcional: traduz o texto antes de narrar. A voz neural precisa de internet.</p>

        <div className="voice-grid" role="listbox" aria-label="Personagens disponíveis">
          {voices.map((v) => (
            <button key={v.id} role="option" aria-selected={sel === v.id}
              className={`voice-card ${sel === v.id ? 'active' : ''}`}
              data-testid={`voice-${v.id}`}
              onClick={() => setSel(v.id)}
              aria-label={`${v.name}, ${v.desc}`}>
              <img src={`/api/voices/avatar/${v.id}.svg`} alt={`Foto da personagem ${v.name}`}
                width={56} height={56} className="voice-photo" />
              <span className="voice-name">{v.name}</span>
              <span className="voice-desc">{v.age} · {v.gender}</span>
            </button>
          ))}
        </div>

        <label className="field"><span>Texto da narração</span>
          <textarea rows={4} value={text} data-testid="voice-text"
            aria-label="Texto para a narração"
            placeholder="Escreve aqui o que a personagem vai dizer…"
            onChange={(e) => setText(e.target.value)} />
        </label>

        <div className="btnrow">
          <label className="field"><span>Traduzir para</span>
            <select value={to} data-testid="voice-translate"
              aria-label="Idioma da narração"
              onChange={(e) => setTo(e.target.value)}>
              {LANGS.map(([k, l]) => <option key={k || 'pt'} value={k}>{l}</option>)}
            </select>
          </label>
          <button className="btn primary" data-testid="voice-generate" disabled={busy}
            onClick={generate} aria-label="Gerar narração e adicionar à timeline"
            style={{ alignSelf: 'flex-end' }}>
            {busy ? '⏳ A gerar…' : '🎙 Gerar narração'}
          </button>
        </div>
        {chosen && <p className="hint" data-testid="voice-chosen">
          Voz selecionada: <b>{chosen.name}</b> — {chosen.desc}</p>}
      </div>
    </div>
  )
}
