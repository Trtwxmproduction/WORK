import { useEffect, useRef, useState } from 'react'
import { useStore } from '../store'
import { api } from '../api'
import { timelineDuration } from '../types'

type Verify = { verified: boolean; resolution?: string; fps?: number; duration?: number;
  hasAudio?: boolean; audioCodec?: string; videoCodec?: string; error?: string }
type Job = { id: string; status: string; progress: number; url?: string; error?: string;
  filesize?: number; verified?: Verify; outputPath?: string; filetype?: string;
  resolution?: string; fps?: number; duration?: number; hasAudio?: boolean; verifyError?: string }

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
  const [fps, setFps] = useState(useStore.getState().tl.fps || 30)
  const [job, setJob] = useState<Job | null>(null)
  const [err, setErr] = useState('')
  const timer = useRef<number | undefined>(undefined)

  useEffect(() => () => window.clearInterval(timer.current), [])

  const start = async () => {
    setErr('')
    const st = useStore.getState()
    try {
      const tlFps = { ...st.tl, fps }
      const { jobId } = await api.beginRender(tlFps, { resolution: reso, quality: qual, fps })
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
              <select value={reso} onChange={(e) => setReso(e.target.value)}
                aria-label="Resolução de exportação" data-testid="export-resolution">
                {RESOS.map((r) => <option key={r.v} value={r.v}>{r.label}</option>)}
              </select>
            </label>
            <label className="field"><span>FPS</span>
              <select value={fps} onChange={(e) => setFps(+e.target.value)}
                aria-label="Imagens por segundo (fps)" data-testid="export-fps">
                {[24, 30, 48, 60, 90, 120, 144, 160].map((v) => <option key={v} value={v}>{v} fps</option>)}
              </select>
            </label>
            <label className="field"><span>Qualidade</span>
              <select value={qual} onChange={(e) => setQual(e.target.value)}
                aria-label="Qualidade de exportação" data-testid="export-quality">
                {QUAL.map((q) => <option key={q.v} value={q.v}>{q.label}</option>)}
              </select>
            </label>
            <div className="btnrow end">
              <button className="btn" onClick={onClose} aria-label="Cancelar exportação" data-testid="export-cancel">Cancelar</button>
              <button className="btn primary" onClick={start} aria-label="Iniciar exportação do vídeo" data-testid="export-start">Exportar</button>
            </div>
          </>
        )}

        {job && (
          <>
            <div className="progress" role="progressbar" aria-valuemin={0} aria-valuemax={100}
              aria-valuenow={Math.round(job.progress * 100)}
              aria-label="Progresso da exportação" data-testid="export-progress">
              <div className="bar" style={{ width: `${Math.round(job.progress * 100)}%` }} />
            </div>
            <p className="center" data-testid="export-status">
              {job.status === 'concluido'
                ? `✅ Concluído! ${((job.filesize || 0) / 1e6).toFixed(1)} MB`
                : job.status === 'erro'
                  ? '❌ Erro no render'
                  : `⏳ A renderizar… ${Math.round(job.progress * 100)}%`}
            </p>
            {job.status === 'concluido' && job.verified && (
              <div className="export-verify" data-testid="export-verify"
                aria-label="Verificação do ficheiro exportado">
                {job.verified.verified
                  ? <p>✅ Ficheiro aberto e descodificado com sucesso</p>
                  : <p>⚠️ Verificação: {job.verified.error || 'falhou'}</p>}
                <p className="hint">
                  {job.filetype} · {job.resolution || '?'} · {job.fps || '?'} fps ·
                  {(job.duration || 0).toFixed(1)}s ·
                  {job.hasAudio ? 'áudio AAC ✓' : 'sem áudio'}
                </p>
                {job.outputPath && <p className="hint" data-testid="export-output-path">{job.outputPath}</p>}
              </div>
            )}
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
