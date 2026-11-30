import { useEffect, useState } from 'react'
import { useStore } from '../store'
import { api } from '../api'

const TASKS: Record<string, { label: string; prompt: string }> = {
  ideias: {
    label: '💡 Ideias de vídeo',
    prompt: 'Dá-me 5 ideias de vídeos curtos e virais para o meu nicho. Para cada uma: título, gancho nos primeiros 3 segundos e estrutura de 30 segundos.',
  },
  roteiro: {
    label: '📝 Roteiro',
    prompt: 'Escreve um roteiro de 30 segundos para um vídeo vertical, com indicações de cena, texto no ecrã e narração. Formato: tabela simples.',
  },
  legendas: {
    label: '#️⃣ Legendas + hashtags',
    prompt: 'Escreve uma legenda envolvente para Instagram/TikTok com call-to-action e 15 hashtags relevantes, em português europeu.',
  },
  traducao: {
    label: '🌐 Traduzir texto',
    prompt: 'Traduz o texto seguinte para inglês, mantendo o tom natural:\n\n',
  },
  titulos: {
    label: '🎯 Títulos chamativos',
    prompt: 'Dá-me 10 títulos curtos e chamativos (máx. 6 palavras) para usar como texto grande no vídeo.',
  },
}

/** Estilos de legendas automáticas — formato igual ao esperado pelo backend (apply_operations) */
export const SUB_STYLES: Record<string, { name: string; size: number; color: string; bg: boolean; bgColor: string; bgAlpha: number; y: number; font: string }> = {
  bonito: { name: 'Bonito', size: 46, color: '#ffffff', bg: true, bgColor: '#0b0b0b', bgAlpha: 0.55, y: 0.85, font: 'Montserrat' },
  tiktok: { name: 'TikTok', size: 54, color: '#ffe23e', bg: true, bgColor: '#0b0b0b', bgAlpha: 0.75, y: 0.82, font: 'Poppins ExtraBold' },
  cinema: { name: 'Cinema', size: 44, color: '#f5efe0', bg: false, bgColor: '#0b0b0b', bgAlpha: 0, y: 0.88, font: 'Bebas Neue' },
}

export default function AIModal({ onClose }: { onClose: () => void }) {
  const [tab, setTab] = useState<'tarefas' | 'editor'>('tarefas')
  const [providers, setProviders] = useState<string[]>([])
  const [provider, setProvider] = useState('anthropic')
  const [task, setTask] = useState('ideias')
  const [prompt, setPrompt] = useState(TASKS.ideias.prompt)
  const [reply, setReply] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  // ---- Editor IA (Fase 5) ----
  const [cmd, setCmd] = useState('')
  const [changes, setChanges] = useState<string[]>([])
  const [segments, setSegments] = useState<{ start: number; end: number; text: string }[] | null>(null)
  const [analysis, setAnalysis] = useState<{ silences: { start: number; end: number }[]; scenes: number[]; duration: number } | null>(null)
  const [subStyle, setSubStyle] = useState<'bonito' | 'tiktok' | 'cinema'>('bonito')

  useEffect(() => {
    api.listProjects().catch(() => {})
    fetch('/api/ai/status').then((r) => r.json()).then((s) => setProviders(s.providers || []))
      .catch(() => setErr('Backend não responde'))
  }, [])

  const send = async () => {
    setBusy(true); setErr(''); setReply('')
    try {
      const r = await fetch('/api/ai/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ provider, prompt }),
      })
      const d = await r.json()
      if (!r.ok) throw new Error(d.detail || 'Erro')
      setReply(d.text)
    } catch (e: any) {
      setErr(e.message || String(e))
    } finally {
      setBusy(false)
    }
  }

  const useAsText = () => {
    const txt = reply.slice(0, 400)
    useStore.getState().addTextClip({ text: txt, dur: 6 })
    onClose()
  }

  // ---------- Editor IA ----------
  const firstVideoAsset = () => {
    const st = useStore.getState()
    const ids = new Set(st.tl.video.map((c) => c.assetId))
    return st.assets.find((a) => ids.has(a.id) && (a.type === 'video' || a.type === 'audio'))
      || st.assets.find((a) => a.type === 'video' || a.type === 'audio')
  }

  const transcribeNow = async () => {
    setBusy(true); setErr(''); setChanges([])
    try {
      const a = firstVideoAsset()
      if (!a) throw new Error('Importa e adiciona um vídeo com som à timeline primeiro')
      const r = await api.aiTranscribe(a.id, null, 'small')
      setSegments(r.segments)
      setChanges([`Transcrição concluída: ${r.segments.length} segmentos (${r.language}).`])
    } catch (e: any) {
      setErr(e.message || String(e))
    } finally {
      setBusy(false)
    }
  }

  const runCommand = async () => {
    setBusy(true); setErr('')
    try {
      if (!segments) {
        // comandos de legendas precisam de transcrição — tenta automaticamente
        if (/legendas?|subt/i.test(cmd)) {
          const a = firstVideoAsset()
          if (a) {
            try {
              const r = await api.aiTranscribe(a.id, null, 'small')
              setSegments(r.segments)
            } catch { /* segue sem segmentos */ }
          }
        }
      }
      let musicAsset: unknown = null
      if (/m[uú]sica|trilha/i.test(cmd)) {
        musicAsset = useStore.getState().assets.find((a) => a.type === 'audio') || null
      }
      const r = await api.aiCommand({
        timeline: useStore.getState().tl,
        text: cmd,
        analysis: analysis || {},
        segments: segments || [],
        subtitleStyle: SUB_STYLES[subStyle],
        musicAsset,
      })
      const msgs = r.detail || r.changes
      setChanges(msgs || [])
      if (r.changes && r.changes.length) {
        useStore.getState().snapshot()
        useStore.getState().loadTimeline(r.timeline)
      }
    } catch (e: any) {
      setErr(e.message || String(e))
    } finally {
      setBusy(false)
    }
  }

  const analyzeNow = async () => {
    setBusy(true); setErr(''); setChanges([])
    try {
      const a = firstVideoAsset()
      if (!a) throw new Error('Importa um vídeo primeiro')
      const r = await api.aiAnalyze(a.id)
      setAnalysis({ silences: r.silences, scenes: r.scenes, duration: r.duration })
      setChanges([
        `Duração: ${r.duration.toFixed(1)}s`,
        `Cenas detetadas: ${r.scenes.length} (${r.scenes.slice(0, 6).map((s) => s.toFixed(1) + 's').join(', ')}${r.scenes.length > 6 ? '…' : ''})`,
        `Silêncios: ${r.silences.length}`, `Nível de áudio: ${r.audioLevel ?? '—'} LUFS`,
      ])
    } catch (e: any) {
      setErr(e.message || String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="modal-back" onClick={onClose}>
      <div className="modal ai" onClick={(e) => e.stopPropagation()}>
        <h3>✨ Assistente IA</h3>
        <div className="btnrow">
          <button className={`btn tiny ${tab === 'tarefas' ? 'active' : ''}`} onClick={() => setTab('tarefas')}>💬 Tarefas</button>
          <button className={`btn tiny ${tab === 'editor' ? 'active' : ''}`} onClick={() => setTab('editor')}>🎬 Editor IA</button>
        </div>
        {tab === 'editor' && (
          <>
            <p className="hint">
              Escreve o que queres e a IA edita a timeline (com undo). Exemplos:
              «remove os silêncios», «adiciona legendas animadas», «transições
              cinematográficas», «filtro de cinema», «remove ruído», «traduz para
              holandês», «anúncio de 30 segundos», «acelera 2x», «adiciona música».
            </p>
            <label className="field"><span>Estilo das legendas automáticas</span>
              <select value={subStyle} onChange={(e) => setSubStyle(e.target.value as any)}>
                <option value="bonito">✨ Bonito (caixa arredondada)</option>
                <option value="tiktok">💥 TikTok (palavra-a-palavra)</option>
                <option value="cinema">🎬 Cinema (elegante)</option>
              </select>
            </label>
            <label className="field"><span>Instrução</span>
              <textarea rows={3} value={cmd} placeholder="ex: remove os silêncios e adiciona legendas animadas"
                onChange={(e) => setCmd(e.target.value)}
                aria-label="Instrução de edição para a IA" data-testid="ai-command" />
            </label>
            <div className="btnrow wrap">
              <button className="btn" disabled={busy} onClick={analyzeNow}>🔍 Analisar vídeo</button>
              <button className="btn" disabled={busy} onClick={transcribeNow}>🎙️ Transcrever áudio</button>
              <button className="btn primary" disabled={busy || !cmd.trim()} onClick={runCommand}
                  aria-label="Aplicar instrução à linha do tempo" data-testid="ai-apply">
                {busy ? 'A editar…' : '🪄 Aplicar à timeline'}
              </button>
            </div>
            {!providers.length && <p className="hint">💡 Sem chaves de IA funciona igual (motor local offline). Com chave em <code>backend/.env</code> os comandos ficam mais flexíveis.</p>}
            {changes.length > 0 && (
              <div className="ai-changes">
                {changes.map((c, i) => <p key={i}>• {c}</p>)}
              </div>
            )}
          </>
        )}
        {tab === 'tarefas' && (
          <>
        {!providers.length && (
          <p className="hint">
            Sem chaves configuradas. Cria o ficheiro <code>backend/.env</code> (copia
            <code> .env.example</code>) e cola a tua chave — Claude, ChatGPT, Groq, OpenRouter ou Gemini.
          </p>
        )}
        <label className="field"><span>Fornecedor</span>
          <select value={provider} onChange={(e) => setProvider(e.target.value)}
            aria-label="Fornecedor de IA" data-testid="ai-provider">
            <option value="anthropic">Claude (Anthropic)</option>
            <option value="openai">ChatGPT (OpenAI)</option>
            <option value="groq">Groq (Llama)</option>
            <option value="openrouter">OpenRouter</option>
            <option value="gemini">Gemini (Google)</option>
          </select>
        </label>
        <div className="btnrow wrap">
          {Object.entries(TASKS).map(([k, v]) => (
            <button key={k} className={`btn tiny ${task === k ? 'active' : ''}`}
              onClick={() => { setTask(k); setPrompt(v.prompt) }}>{v.label}</button>
          ))}
        </div>
        <label className="field"><span>Pedido</span>
          <textarea rows={5} value={prompt} onChange={(e) => setPrompt(e.target.value)} />
        </label>
        <div className="btnrow end">
          <button className="btn" onClick={onClose}>Fechar</button>
          <button className="btn primary" disabled={busy} onClick={send} aria-label="Enviar pedido à IA" data-testid="ai-send">
            {busy ? 'A pensar…' : 'Enviar'}
          </button>
        </div>
        {err && <pre className="error">{err}</pre>}
        {reply && (
          <>
            <label className="field"><span>Resposta</span>
              <textarea rows={8} value={reply} onChange={(e) => setReply(e.target.value)} />
            </label>
            <div className="btnrow end">
              <button className="btn" onClick={() => navigator.clipboard?.writeText(reply)}>📋 Copiar</button>
              <button className="btn primary" onClick={useAsText}>🅣 Usar como texto no vídeo</button>
            </div>
          </>
        )}
          </>
        )}
        <button className="btn close" onClick={onClose}>✕</button>
      </div>
    </div>
  )
}
