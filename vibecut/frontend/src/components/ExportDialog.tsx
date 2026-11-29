import { useEffect, useRef, useState } from 'react'
import { useStore } from '../store'
import { api } from '../api'
import { timelineDuration } from '../types'

type Job = { id: string; status: string; progress: number; url?: string; error?: string; filesize?: number }

const RESOS = [
  { v: '720', label: '720p' },
  { v: '1080', label: '1080p (HD)' },
  { v: '1440', label: '1440p' },
  { v: '1800', label: '1800p' },
  { v: '2160', label: '4K' },
  { v: '4320', label: '8K' },
]
const QUAL = [
  { v: 'alta', label: 'Alta' },
  { v: 'media', label: 'Média' },
  { v: 'leve', label: 'Leve' },
]

export default function ExportDialog({ onClose }: { onClose: () => void }) {
  const [reso, setReso] = useState('1080')
  const [qual, setQual] = useState('media')
  const [job, setJob] = useState<Job | null>(null)
  const [err, setErr] = useState('')
  const timer = useRef<number | undefined>(undefined)

  useEffect(() => () => window.clearInterval(timer.current), [])

  const start = async () => {
    setErr('')
    const st = useStore.getState()
    try {
      const { jobId } = await api.beginRender(st.tl, { resolution: reso, quality: qual, fps: st.tl.fps })
      setJob({ id: jobId, status: 'a_iniciar', progress: 0 })
      timer.current = window.setInterval(async () => {
        try {
          const s = await api.jobStatus(jobId)
          setJob(s)
          if (s.status === 'concluido' || s.status === 'erro') window.clearInterval(timer.current)
        } catch (e: any) {
          setErr(e.message)
          window.clearInterval(timer.current)
        }
      }, 800)
    } catch (e: any) {
      setErr(e.message || String(e))
    }
  }

  const dur = timelineDuration(useStore.getState().tl)

  return (
    <div className="modal-back" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h3>⬇ Exportar MP4 (H.264)</h3>
        <p className="hint">Duração da linha do tempo: {dur.toFixed(1)}s — renderizado pelo FFmpeg no teu computador.</p>

        {!job && (
          <>
            <label className="field"><span>Resolução</span>
              <select value={reso} onChange={(e) => setReso(e.target.value)}>
                {RESOS.map((r) => <option key={r.v} value={r.v}>{r.label}</option>)}
              </select>
            </label>
            <label className="field"><span>Qualidade</span>
              <select value={qual} onChange={(e) => setQual(e.target.value)}>
                {QUAL.map((q) => <option key={q.v} value={q.v}>{q.label}</option>)}
              </select>
            </label>
            <div className="btnrow end">
              <button className="btn" onClick={onClose}>Cancelar</button>
              <button className="btn primary" onClick={start}>Exportar</button>
            </div>
          </>
        )}

        {job && (
          <>
            <div className="progress"><div className="bar" style={{ width: `${Math.round(job.progress * 100)}%` }} /></div>
            <p className="center">
              {job.status === 'concluido'
                ? `✅ Concluído! ${((job.filesize || 0) / 1e6).toFixed(1)} MB`
                : job.status === 'erro'
                  ? '❌ Erro no render'
                  : `⏳ A renderizar… ${Math.round(job.progress * 100)}%`}
            </p>
            {job.status === 'concluido' && (
              <div className="btnrow end">
                <a className="btn primary" href={job.url} download="vibecut.mp4">Descarregar MP4</a>
              </div>
            )}
            {job.status === 'erro' && <pre className="error">{job.error}</pre>}
          </>
        )}

        {err && <pre className="error">{err}</pre>}
        <button className="btn close" onClick={onClose}>✕</button>
      </div>
    </div>
  )
}
