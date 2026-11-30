import { useEffect, useState } from 'react'
import { useStore } from './store'
import { api } from './api'
import { Timeline, emptyTimeline } from './types'
import MediaLibrary from './components/MediaLibrary'
import Preview from './components/Preview'
import TimelineView from './components/Timeline'
import Inspector from './components/Inspector'
import ExportDialog from './components/ExportDialog'
import AIModal from './components/AIModal'
import TemplateModal from './components/TemplateModal'
import FashionModal from './components/FashionModal'
import VoicesModal from './components/VoicesModal'

type InstallPromptEvent = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> }

export default function App() {
  const [showExport, setShowExport] = useState(false)
  const [showAI, setShowAI] = useState(false)
  const [showTpl, setShowTpl] = useState(false)
  const [showFashion, setShowFashion] = useState(false)
  const [showVoices, setShowVoices] = useState(false)
  const [panel, setPanel] = useState<'media' | 'props'>('media')
  const [projName, setProjName] = useState('sem-nome')
  const [installEvt, setInstallEvt] = useState<InstallPromptEvent | null>(null)
  const [offlineReady, setOfflineReady] = useState(false)
  const toast = useStore((s) => s.toast)
  const loading = useStore((s) => s.loading)
  const tl = useStore((s) => s.tl)

  // arranque: carregar mídia + autosave do servidor
  useEffect(() => {
    useStore.getState().loadAssets()
    api.loadProject('_autosave')
      .then((p) => {
        if (p?.timeline && confirm('Restaurar o último projeto guardado?')) {
          useStore.getState().loadTimeline(p.timeline)
        }
      })
      .catch(() => {})
    // PWA: instalável no desktop/mobile + service worker para uso offline
    const onInstall = (e: Event) => { e.preventDefault(); setInstallEvt(e as InstallPromptEvent) }
    window.addEventListener('beforeinstallprompt', onInstall)
    if (navigator.serviceWorker) {
      navigator.serviceWorker.register('/sw.js')
        .then(() => setOfflineReady(true))
        .catch(() => {})
    }
    return () => window.removeEventListener('beforeinstallprompt', onInstall)
  }, [])

  // autosave (localStorage + backend) com debounce
  useEffect(() => {
    const h = setTimeout(() => {
      try { localStorage.setItem('vibecut.autosave', JSON.stringify({ timeline: tl })) } catch { /* ignora */ }
      api.saveProject('_autosave', { timeline: tl }).catch(() => {})
    }, 900)
    return () => clearTimeout(h)
  }, [tl])

  // atalhos de teclado
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return
      const st = useStore.getState()
      if (e.code === 'Space') { e.preventDefault(); st.setPlaying(!st.playing) }
      if (e.key === 's' || e.key === 'S') st.splitAt()
      if (e.key === 'd' || e.key === 'D') { if (st.sel) st.duplicateClip(st.sel.kind, st.sel.id) }
      if (e.key === 'Delete' || e.key === 'Backspace') { if (st.sel) st.removeClip(st.sel.kind, st.sel.id) }
      if (e.ctrlKey && e.key === 'z') { e.preventDefault(); st.undo() }
      if (e.ctrlKey && (e.key === 'y' || (e.shiftKey && e.key === 'Z'))) { e.preventDefault(); st.redo() }
      if (e.key === 'ArrowRight') st.setPlayhead(st.playhead + (e.shiftKey ? 1 : 0.1))
      if (e.key === 'ArrowLeft') st.setPlayhead(Math.max(0, st.playhead - (e.shiftKey ? 1 : 0.1)))
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const saveAs = async () => {
    const name = prompt('Nome do projeto:', projName)
    if (!name) return
    setProjName(name)
    const st = useStore.getState()
    await api.saveProject(name, { timeline: st.tl, assetIds: st.projectAssets })
    useStore.getState().setToast(`Projeto "${name}" guardado`)
  }

  const openProj = async () => {
    const list = await api.listProjects().catch(() => [])
    const name = prompt('Projetos: ' + (list.join(', ') || '(nenhum)') + '\nNome para abrir:', list[list.length - 1] || '')
    if (!name) return
    try {
      const p = await api.loadProject(name)
      useStore.getState().loadTimeline(p.timeline as Timeline)
      const st = useStore.getState()
      const ids: string[] = (p as any).assetIds
        || [...st.tl.video, ...st.tl.audio].map((c: any) => c.assetId).filter(Boolean)
      st.setProjectAssets(Array.isArray(ids) ? ids : [])
      useStore.getState().setToast(`Projeto "${name}" aberto`)
    } catch (e: any) {
      useStore.getState().setToast('Erro: ' + (e.message || e))
    }
  }

  const newProj = () => {
    if (!confirm('Criar um novo projeto? A linha do tempo atual será limpa (a mídia fica na biblioteca).')) return
    useStore.getState().newProject()
    setProjName('sem-nome')
    useStore.getState().setToast('Novo projeto criado — importa a mídia que quiseres usar')
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="logo"><img src="/logo.png" alt="VibeCut AI" className="logo-mark" /> VIBECUT <span className="logo-ai">BY TRTWXM</span></div>
        <div className="actions">
          {installEvt && (
            <button className="btn" data-testid="btn-install"
              aria-label="Instalar VibeCut como aplicação no computador"
              onClick={async () => {
                installEvt.prompt()
                const ch = await installEvt.userChoice
                setInstallEvt(null)
                useStore.getState().setToast(ch.outcome === 'accepted' ? 'VibeCut instalado 🎉' : 'Instalação cancelada')
              }}
              title="Instalar VibeCut no computador (funciona offline)">
              ⤓ Instalar app
            </button>
          )}
          {offlineReady && !installEvt && (
            <span className="offline-badge" data-testid="offline-ready" title="Funciona offline — app instalável pelo menu do navegador">⚡ Offline</span>
          )}
          <button className="btn" data-testid="btn-voices"
            aria-label="Abrir narração com vozes de personagens"
            onMouseEnter={() => useStore.getState().loadVoices()}
            onClick={() => { useStore.getState().loadVoices(); setShowVoices(true) }}
            title="Narração com 6 vozes PT-PT (homem/mulher, adulto/jovem/criança)">
            🗣 Vozes
          </button>
          <button className="btn" onClick={() => setShowAI(true)} aria-label="Abrir assistente de inteligência artificial" data-testid="btn-ai">✨ IA</button>
          <button className="btn tpl-hero" onClick={() => setShowFashion(true)}
            aria-label="Abrir templates editoriais de moda 9:16" data-testid="btn-fashion">
            ✦ Templates 9:16
          </button>
          <button className="btn" onClick={() => setShowTpl(true)} aria-label="Abrir templates inteligentes" data-testid="btn-templates">🧤 Templates</button>
          <button className="btn" onClick={newProj} aria-label="Criar novo projeto" data-testid="btn-new-project">🆕 Novo</button>
          <button className="btn" onClick={saveAs} aria-label="Guardar projeto" data-testid="btn-save">💾 Guardar</button>
          <button className="btn" onClick={openProj} aria-label="Abrir projeto" data-testid="btn-open">📂 Abrir</button>
          <button className="btn primary" onClick={() => setShowExport(true)} aria-label="Exportar vídeo" data-testid="btn-export">⬇ Exportar</button>
        </div>
      </header>

      <main className="workspace">
        <aside className={`left ${panel === 'media' ? 'open' : ''}`}>
          <MediaLibrary />
        </aside>

        <section className="center">
          <Preview />
        </section>

        <aside className={`right ${panel === 'props' ? 'open' : ''}`}>
          <Inspector />
        </aside>
      </main>

      <TimelineView />

      {/* barra só em telemóvel */}
      <nav className="mobile-tabs">
        <button className={panel === 'media' ? 'active' : ''} onClick={() => setPanel('media')}>📼 Mídia</button>
        <button onClick={() => useStore.getState().addTextClip()}>🅣 Texto</button>
        <button className="tpl-hero" onClick={() => setShowFashion(true)} aria-label="Abrir templates editoriais" data-testid="btn-fashion-mobile">✦ Tmpl</button>
        <button className={panel === 'props' ? 'active' : ''} onClick={() => setPanel('props')}>🎛 Ajustes</button>
      </nav>

      {loading && <div className="spinner">⏳</div>}
      {toast && <div className="toast" onClick={() => useStore.getState().setToast('')}>{toast}</div>}
      {showExport && <ExportDialog onClose={() => setShowExport(false)} />}
      {showAI && <AIModal onClose={() => setShowAI(false)} />}
      {showTpl && <TemplateModal onClose={() => setShowTpl(false)} />}
      {showFashion && <FashionModal onClose={() => setShowFashion(false)} />}
      {showVoices && <VoicesModal onClose={() => setShowVoices(false)} />}
      <div className="version">{tl.video.length + tl.audio.length + tl.text.length + tl.overlay.length} clips · VIBECUT BY TRTWXM 0.2</div>
    </div>
  )
}

export { emptyTimeline }
