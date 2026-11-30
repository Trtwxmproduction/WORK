import { useEffect, useRef, useState } from 'react'
import { useStore } from '../store'
import { Asset } from '../types'
import { api } from '../api'

type SfxItem = { name: string; file: string; url: string; duration: number; category: string; imported: string | null }

export default function MediaLibrary() {
  const assets = useStore((s) => s.assets)
  const loading = useStore((s) => s.loading)
  const fileRef = useRef<HTMLInputElement>(null)
  const sfxFileRef = useRef<HTMLInputElement>(null)
  const projectAssets = useStore((s) => s.projectAssets)
  const [filter, setFilter] = useState<'all' | 'video' | 'audio' | 'image'>('all')
  const [showAll, setShowAll] = useState(false)
  const [sfx, setSfx] = useState<SfxItem[]>([])
  const [playing, setPlaying] = useState<string | null>(null)
  const [sfxCat, setSfxCat] = useState<string>('Todas')
  const [sfxQ, setSfxQ] = useState('')
  const audioRef = useRef<HTMLAudioElement | null>(null)

  const loadSfx = () => api.listSfx().then(setSfx).catch(() => {})
  useEffect(() => { loadSfx() }, [])

  const previewSfx = (it: SfxItem) => {
    if (audioRef.current) { audioRef.current.pause(); audioRef.current = null }
    if (playing === it.name) { setPlaying(null); return }
    const a = new Audio(it.url)
    a.volume = 0.9
    a.onended = () => setPlaying(null)
    a.play().catch(() => {})
    audioRef.current = a
    setPlaying(it.name)
  }

  const addSfx = async (it: SfxItem) => {
    try {
      const asset = it.imported ? undefined : await api.importSfx(it.name)
      if (asset) useStore.getState().loadAssets()
      const list = await api.listSfx()
      setSfx(list)
      const cur = list.find((x) => x.name === it.name)
      const aid = asset?.id || cur?.imported
      if (!aid) return
      const a = useStore.getState().assets.find((x) => x.id === aid)
      if (a) useStore.getState().addAudioClip(a)
    } catch { /* ignora */ }
  }

  const inProject = (a: Asset) => showAll || projectAssets.includes(a.id)
  const shown = assets.filter((a) => inProject(a) && (filter === 'all' || a.type === filter))

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault()
    if (e.dataTransfer.files?.length) useStore.getState().importFiles(e.dataTransfer.files)
  }

  const tapAdd = (a: Asset) => {
    useStore.getState().addToProject(a.id)
    if (a.type === 'audio') useStore.getState().addAudioClip(a)
    else useStore.getState().addVideoClip(a)
  }

  return (
    <div className="media-lib" onDragOver={(e) => e.preventDefault()} onDrop={onDrop}>
      <div className="dropzone" onClick={() => fileRef.current?.click()} role="button" tabIndex={0}
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fileRef.current?.click() } }}
        aria-label="Importar vídeos, fotos e áudio: toque ou arrasta ficheiros aqui"
        data-testid="media-dropzone" title="Importar vídeos, fotos e áudio">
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
          <button key={k} className={`btn tiny ${filter === k ? 'active' : ''}`} onClick={() => setFilter(k)}
            aria-label={`Filtrar mídia: ${lab}`} data-testid={`media-filter-${k}`}>{lab}</button>
        ))}
        <button className={`btn tiny ${showAll ? 'active' : ''}`}
          onClick={() => setShowAll((v) => !v)}
          aria-label={showAll ? 'Mostrar apenas a mídia deste projeto' : 'Mostrar toda a biblioteca'}
          data-testid="media-toggle-library"
          title={showAll ? 'Mostrar apenas deste projeto' : 'Mostrar também a mídia de outros projetos'}>
          {showAll ? '📁 biblioteca toda' : '📂 este projeto'}
        </button>
      </div>
      <div className="asset-list">
        {shown.map((a) => (
          <div
            key={a.id}
            className="asset"
            data-testid={`asset-${a.id}`}
            aria-label={`Mídia ${a.name}, tipo ${a.type}, duração ${a.duration.toFixed(1)} segundos, vídeo ${a.hasVideo ? 'sim' : 'não'}, áudio ${a.hasAudio ? 'sim' : 'não'}`}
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
                <span className={`tag ${a.hasAudio ? '' : 'mute'}`}
                  title={a.hasVideo && a.hasAudio ? 'Vídeo + Áudio' : a.hasVideo ? 'Só vídeo (sem áudio)' : 'Só áudio'}>
                  {a.hasVideo && a.hasAudio ? 'V+A' : a.hasVideo ? 'V' : 'A'}
                </span>
                {!projectAssets.includes(a.id) && (
                  <button className="btn tiny" onClick={() => useStore.getState().addToProject(a.id)}
                    aria-label={`Importar ${a.name} para este projeto`} data-testid={`asset-add-project-${a.id}`}
                    title="Usar esta mídia neste projeto">⧉</button>
                )}
                <button className="btn tiny" onClick={() => tapAdd(a)} title="Adicionar à linha do tempo"
                  aria-label={`Adicionar ${a.name} à linha do tempo`} data-testid={`asset-add-timeline-${a.id}`}>＋</button>
                <button
                  className="btn tiny danger"
                  title="Apagar da biblioteca"
                  aria-label={`Apagar ${a.name} da biblioteca`}
                  data-testid={`asset-delete-${a.id}`}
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
      <h4 className="sfx-title">💥 Efeitos sonoros ({sfx.length})</h4>
      <div className="sfx-cats">
        {['Todas', ...Array.from(new Set(sfx.map((i) => i.category)))].map((cat) => (
          <button key={cat} className={`sfx-chip ${sfxCat === cat ? 'active' : ''}`}
            onClick={() => setSfxCat(cat)} aria-pressed={sfxCat === cat}>{cat}</button>
        ))}
      </div>
      <input className="sfx-search" type="search" placeholder="🔎 Procurar efeito…"
        value={sfxQ} onChange={(e) => setSfxQ(e.target.value)}
        aria-label="Procurar efeito sonoro" data-testid="sfx-search" />
      <div className="sfx-list">
        {sfx.filter((it) => (sfxCat === 'Todas' || it.category === sfxCat) &&
          (!sfxQ || it.name.toLowerCase().includes(sfxQ.toLowerCase()))).map((it) => (
          <div key={it.file} className="sfx-item">
            <button className="btn tiny" title="Ouvir" onClick={() => previewSfx(it)}>
              {playing === it.name ? '⏸' : '▶'}
            </button>
            <span className="sfx-name" title={it.name}>{it.name}</span>
            <span className="sfx-dur">{it.duration ? it.duration.toFixed(1) + 's' : ''}</span>
            <button className="btn tiny" title="Adicionar à linha do tempo" onClick={() => addSfx(it)}>＋</button>
          </div>
        ))}
        {!sfx.length && <p className="hint">Sem efeitos ainda — carrega os teus mp3/wav aqui.</p>}
        {sfx.length > 0 && !sfx.some((it) => (sfxCat === 'Todas' || it.category === sfxCat) &&
          (!sfxQ || it.name.toLowerCase().includes(sfxQ.toLowerCase()))) && (
          <p className="hint">Nenhum efeito corresponde à procura.</p>
        )}
      </div>
      <div className="btnrow">
        <button className="btn tiny" onClick={() => sfxFileRef.current?.click()}>⬆ Carregar SFX para a biblioteca</button>
      </div>
      <input
        ref={sfxFileRef}
        type="file"
        multiple
        accept="audio/*"
        hidden
        onChange={async (e) => {
          for (const f of Array.from(e.target.files || [])) {
            await api.uploadSfx(f).catch(() => {})
          }
          e.target.value = ''
          loadSfx()
        }}
      />
      <div className="text-add">
        <button className="btn wide" onClick={() => useStore.getState().addTextClip()}>🅣 Adicionar texto</button>
      </div>
    </div>
  )
}

function iconFor(t: string) {
  return t === 'audio' ? '🎵' : t === 'image' ? '🖼' : '🎬'
}
