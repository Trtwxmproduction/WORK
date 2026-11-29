import { useRef, useState } from 'react'
import { useStore } from '../store'
import { Asset } from '../types'
import { api } from '../api'

export default function MediaLibrary() {
  const assets = useStore((s) => s.assets)
  const loading = useStore((s) => s.loading)
  const fileRef = useRef<HTMLInputElement>(null)
  const [filter, setFilter] = useState<'all' | 'video' | 'audio' | 'image'>('all')

  const shown = assets.filter((a) => filter === 'all' || a.type === filter)

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault()
    if (e.dataTransfer.files?.length) useStore.getState().importFiles(e.dataTransfer.files)
  }

  const tapAdd = (a: Asset) => {
    if (a.type === 'audio') useStore.getState().addAudioClip(a)
    else useStore.getState().addVideoClip(a)
  }

  return (
    <div className="media-lib" onDragOver={(e) => e.preventDefault()} onDrop={onDrop}>
      <div className="dropzone" onClick={() => fileRef.current?.click()} role="button" title="Importar vídeos, fotos e áudio">
        <span className="plus">＋</span>
        <span>{loading ? 'A importar…' : 'Importar mídia'}</span>
        <small>toque ou arrasta ficheiros aqui</small>
      </div>
      <input
        ref={fileRef}
        type="file"
        multiple
        accept="video/*,audio/*,image/*"
        hidden
        onChange={(e) => {
          if (e.target.files?.length) useStore.getState().importFiles(e.target.files)
          e.target.value = ''
        }}
      />
      <div className="filters">
        {([['all', 'Tudo'], ['video', '🎬 Vídeos'], ['audio', '🎵 Música/Áudio'], ['image', '🖼 Fotos']] as const).map(([k, lab]) => (
          <button key={k} className={`btn tiny ${filter === k ? 'active' : ''}`} onClick={() => setFilter(k)}>{lab}</button>
        ))}
      </div>
      <div className="asset-list">
        {shown.map((a) => (
          <div
            key={a.id}
            className="asset"
            draggable
            onDragStart={(e) => {
              e.dataTransfer.setData('text/plain', JSON.stringify({ assetId: a.id, type: a.type }))
              e.dataTransfer.effectAllowed = 'copy'
            }}
            onDoubleClick={() => tapAdd(a)}
          >
            <div className="thumb">
              {a.thumb ? <img src={a.thumb} alt="" loading="lazy" /> : <span className="ph">{iconFor(a.type)}</span>}
              <span className="dur">{a.duration ? a.duration.toFixed(1) + 's' : ''}</span>
            </div>
            <div className="meta">
              <div className="name" title={a.name}>{a.name}</div>
              <div className="row">
                <span className="tag">{a.type}</span>
                <button className="btn tiny" onClick={() => tapAdd(a)} title="Adicionar à linha do tempo">＋</button>
                <button
                  className="btn tiny danger"
                  title="Apagar da biblioteca"
                  onClick={async () => {
                    try { await api.removeMedia(a.id) } catch { /* ignora */ }
                    useStore.getState().loadAssets()
                  }}
                >🗑</button>
              </div>
            </div>
          </div>
        ))}
        {!shown.length && <p className="hint">Ainda não há mídia{filter !== 'all' ? ' deste tipo' : ''}. Importa vídeos, fotos ou música para começar.</p>}
      </div>
      <div className="text-add">
        <button className="btn wide" onClick={() => useStore.getState().addTextClip()}>🅣 Adicionar texto</button>
      </div>
    </div>
  )
}

function iconFor(t: string) {
  return t === 'audio' ? '🎵' : t === 'image' ? '🖼' : '🎬'
}
