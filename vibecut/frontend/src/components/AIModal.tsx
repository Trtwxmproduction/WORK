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

export default function AIModal({ onClose }: { onClose: () => void }) {
  const [providers, setProviders] = useState<string[]>([])
  const [provider, setProvider] = useState('anthropic')
  const [task, setTask] = useState('ideias')
  const [prompt, setPrompt] = useState(TASKS.ideias.prompt)
  const [reply, setReply] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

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

  return (
    <div className="modal-back" onClick={onClose}>
      <div className="modal ai" onClick={(e) => e.stopPropagation()}>
        <h3>✨ Assistente IA</h3>
        {!providers.length && (
          <p className="hint">
            Sem chaves configuradas. Cria o ficheiro <code>backend/.env</code> (copia
            <code> .env.example</code>) e cola a tua chave — Claude, ChatGPT, Groq, OpenRouter ou Gemini.
          </p>
        )}
        <label className="field"><span>Fornecedor</span>
          <select value={provider} onChange={(e) => setProvider(e.target.value)}>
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
          <button className="btn primary" disabled={busy} onClick={send}>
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
        <button className="btn close" onClick={onClose}>✕</button>
      </div>
    </div>
  )
}
