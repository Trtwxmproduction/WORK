import { create } from 'zustand'
import {
  Asset, Clip, Selection, TClip, Timeline, VClip, AClip, OClip,
  emptyTimeline, timelineDuration, uid, transDur,
} from './types'
import { api } from './api'

type VoicePersona = { id: string; name: string; desc: string; gender: string; age: string }

type Store = {
  assets: Asset[]
  voices: VoicePersona[]
  projectAssets: string[]
  mediaErrors: Record<string, string>
  tl: Timeline
  sel: Selection
  playhead: number
  playing: boolean
  zoom: number // px por segundo
  /** beleza: manter premido para comparar antes/depois (desativa o passe beauty na preview) */
  beautyCompare: boolean
  /** beleza: painel aberto + ferramenta ativa (partilhado entre rail e carrossel) */
  beautyOpen: boolean
  beautyActive: string
  loading: boolean
  toast: string
  past: Timeline[]
  future: Timeline[]

  setToast: (s: string) => void
  loadAssets: () => Promise<void>
  loadVoices: () => Promise<void>
  importFiles: (files: FileList | File[]) => Promise<void>
  setSel: (s: Selection) => void
  setPlayhead: (t: number) => void
  setPlaying: (p: boolean) => void
  setZoom: (z: number) => void
  setBeautyCompare: (b: boolean) => void
  setBeautyOpen: (b: boolean) => void
  setBeautyActive: (s: string) => void
  setAspect: (a: Timeline['aspect']) => void
  setProjectAssets: (ids: string[]) => void
  addToProject: (assetId: string) => void
  setMediaError: (clipId: string, msg: string) => void
  newProject: () => void

  addVideoClip: (asset: Asset) => void
  addAudioClip: (asset: Asset) => void
  addTextClip: (t?: Partial<TClip>) => void
  addOverlayClip: (asset: Asset, opts?: Partial<OClip>) => void
  patchClip: (kind: Clip['kind'], id: string, patch: Partial<Clip>, commit?: boolean) => void
  moveVideoClip: (id: string, dir: -1 | 1) => void
  splitAt: () => void
  removeClip: (kind: Clip['kind'], id: string) => void
  duplicateClip: (kind: Clip['kind'], id: string) => void
  undo: () => void
  redo: () => void
  snapshot: () => void
  loadTimeline: (tl: Timeline) => void
}

function cloneTL(tl: Timeline): Timeline {
  return JSON.parse(JSON.stringify(tl))
}

export const useStore = create<Store>((set, get) => ({
  assets: [],
  voices: [],
  projectAssets: [],
  mediaErrors: {},
  tl: emptyTimeline(),
  sel: null,
  playhead: 0,
  playing: false,
  zoom: 60,
  beautyCompare: false,
  beautyOpen: false,
  beautyActive: '',
  loading: false,
  toast: '',
  past: [],
  future: [],

  setToast: (s) => set({ toast: s }),

  loadAssets: async () => {
    try {
      const assets = await api.listMedia()
      set({ assets })
    } catch {
      set({ toast: 'Backend não responde — arranca o servidor (python backend/run.py)' })
    }
  },

  loadVoices: async () => {
    if (get().voices.length) return
    try {
      const r = await api.listVoices()
      set({ voices: r.voices })
    } catch { /* backend offline — o modal mostra o erro ao gerar */ }
  },

  importFiles: async (files) => {
    set({ loading: true })
    try {
      for (const f of Array.from(files)) {
        const a = await api.upload(f)
        set((st) => ({ assets: [...st.assets, a],
          projectAssets: st.projectAssets.includes(a.id) ? st.projectAssets : [...st.projectAssets, a.id] }))
      }
      set({ toast: 'Importação concluída' })
    } catch (e: any) {
      set({ toast: 'Erro ao importar: ' + (e?.message || e) })
    } finally {
      set({ loading: false })
    }
  },

  setSel: (s) => set({ sel: s }),
  setPlayhead: (t) => set({ playhead: t }),
  setPlaying: (p) => set({ playing: p }),
  setZoom: (z) => set({ zoom: Math.min(240, Math.max(16, z)) }),
  setBeautyCompare: (b) => set({ beautyCompare: b }),
  setBeautyOpen: (b) => set({ beautyOpen: b }),
  setBeautyActive: (s) => set({ beautyActive: s }),

  setAspect: (a) => {
    get().snapshot()
    set((st) => ({ tl: { ...st.tl, aspect: a } }))
  },

  setProjectAssets: (ids) => set({ projectAssets: ids }),

  addToProject: (assetId) => set((st) => ({
    projectAssets: st.projectAssets.includes(assetId) ? st.projectAssets : [...st.projectAssets, assetId],
  })),

  setMediaError: (clipId, msg) => set((st) => {
    const next = { ...st.mediaErrors }
    if (msg) next[clipId] = msg
    else delete next[clipId]
    return { mediaErrors: next }
  }),

  newProject: () => {
    get().snapshot()
    set({ tl: emptyTimeline(), sel: null, playhead: 0, playing: false,
      projectAssets: [], mediaErrors: {} })
  },

  snapshot: () => {
    const { tl, past } = get()
    set({ past: [...past.slice(-40), cloneTL(tl)], future: [] })
  },

  loadTimeline: (tl) => set({ tl, sel: null, playhead: 0 }),

  addVideoClip: (asset) => {
    get().snapshot()
    set((st) => {
      const c: VClip = {
        id: uid(), kind: 'video', assetId: asset.id,
        dur: Math.max(0.2, asset.type === 'image' ? 4 : asset.duration),
        srcIn: 0, speed: 1, volume: 1, muted: false,
        fadeIn: 0, fadeOut: 0, fit: 'cover',
        transition: { type: 'none', dur: 0.5 },
      }
      return { tl: { ...st.tl, video: [...st.tl.video, c] }, sel: { kind: 'video', id: c.id } }
    })
  },

  addAudioClip: (asset) => {
    get().snapshot()
    set((st) => {
      const end = Math.max(
        st.tl.audio.reduce((m, c) => Math.max(m, c.start + c.dur), 0),
        timelineDuration(st.tl))
      const c: AClip = {
        id: uid(), kind: 'audio', assetId: asset.id,
        start: end, dur: asset.duration || 10, srcIn: 0,
        speed: 1, volume: 1, fadeIn: 0, fadeOut: 0,
      }
      return { tl: { ...st.tl, audio: [...st.tl.audio, c] }, sel: { kind: 'audio', id: c.id } }
    })
  },

  addOverlayClip: (asset, opts) => {
    get().snapshot()
    set((st) => {
      const c: OClip = {
        id: uid(), kind: 'overlay', assetId: asset.id,
        start: Math.round(st.playhead * 10) / 10,
        dur: Math.max(0.2, asset.type === 'image' ? 4 : asset.duration),
        srcIn: 0, speed: 1, x: 0.7, y: 0.7, scale: 0.3,
        muted: true, volume: 1, fadeIn: 0, fadeOut: 0, fit: 'cover',
        chroma: null,
        ...opts,
      }
      return { tl: { ...st.tl, overlay: [...st.tl.overlay, c] }, sel: { kind: 'overlay', id: c.id } }
    })
  },

  addTextClip: (t) => {
    get().snapshot()
    set((st) => {
      const c: TClip = {
        id: uid(), kind: 'text', text: 'O teu texto aqui',
        start: Math.round(st.playhead * 10) / 10, dur: 4,
        x: 0.5, y: 0.8, size: 56, color: '#ffffff', bg: false,
        bgColor: '#000000', bgAlpha: 0.45, bold: true, italic: false,
        font: 'Montserrat', fadeIn: 0.3, fadeOut: 0.3,
        animIn: 'fade', animOut: 'fade',
        ...t,
      }
      return { tl: { ...st.tl, text: [...st.tl.text, c] }, sel: { kind: 'text', id: c.id } }
    })
  },

  patchClip: (kind, id, patch, commit = true) => {
    if (commit) get().snapshot()
    set((st) => {
      const tl = st.tl
      if (kind === 'video') {
        return { tl: { ...tl, video: tl.video.map((c) => (c.id === id ? ({ ...c, ...patch } as VClip) : c)) } }
      }
      if (kind === 'audio') {
        return { tl: { ...tl, audio: tl.audio.map((c) => (c.id === id ? ({ ...c, ...patch } as AClip) : c)) } }
      }
      if (kind === 'overlay') {
        return { tl: { ...tl, overlay: tl.overlay.map((c) => (c.id === id ? ({ ...c, ...patch } as OClip) : c)) } }
      }
      return { tl: { ...tl, text: tl.text.map((c) => (c.id === id ? ({ ...c, ...patch } as TClip) : c)) } }
    })
  },

  moveVideoClip: (id, dir) => {
    get().snapshot()
    set((st) => {
      const v = [...st.tl.video]
      const i = v.findIndex((c) => c.id === id)
      const jn = i + dir
      if (i < 0 || jn < 0 || jn >= v.length) return {}
      ;[v[i], v[jn]] = [v[jn], v[i]]
      return { tl: { ...st.tl, video: v } }
    })
  },

  splitAt: () => {
    const { sel, playhead, tl } = get()
    if (!sel) { set({ toast: 'Seleciona um clip primeiro' }); return }
    if (sel.kind === 'video') {
      const starts: number[] = []
      let acc = 0
      tl.video.forEach((c, i) => { starts.push(acc); acc += c.dur - transDur(tl.video, i) })
      const i = tl.video.findIndex((c) => c.id === sel.id)
      const c = tl.video[i]
      const local = playhead - starts[i]
      if (local <= 0.05 || local >= c.dur - 0.05) { set({ toast: 'Move o cursor para dentro do clip' }); return }
      get().snapshot()
      const left: VClip = { ...c, dur: local, transition: { type: 'none', dur: 0.5 } }
      const right: VClip = { ...c, id: uid(), dur: c.dur - local, srcIn: c.srcIn + local * c.speed }
      const v = [...tl.video]
      v.splice(i, 1, left, right)
      set({ tl: { ...tl, video: v }, sel: { kind: 'video', id: right.id } })
    } else if (sel.kind === 'audio') {
      const i = tl.audio.findIndex((c) => c.id === sel.id)
      const c = tl.audio[i]
      const local = playhead - c.start
      if (local <= 0.05 || local >= c.dur - 0.05) { set({ toast: 'Move o cursor para dentro do clip' }); return }
      get().snapshot()
      const left: AClip = { ...c, dur: local }
      const right: AClip = { ...c, id: uid(), start: playhead, dur: c.dur - local, srcIn: c.srcIn + local * c.speed }
      const a = [...tl.audio]
      a.splice(i, 1, left, right)
      set({ tl: { ...tl, audio: a }, sel: { kind: 'audio', id: right.id } })
    } else if (sel.kind === 'text') {
      const i = tl.text.findIndex((c) => c.id === sel.id)
      const c = tl.text[i]
      const local = playhead - c.start
      if (local <= 0.05 || local >= c.dur - 0.05) { set({ toast: 'Move o cursor para dentro do clip' }); return }
      get().snapshot()
      const left: TClip = { ...c, dur: local, fadeOut: 0.2 }
      const right: TClip = { ...c, id: uid(), start: playhead, dur: c.dur - local, fadeIn: 0.2 }
      const t = [...tl.text]
      t.splice(i, 1, left, right)
      set({ tl: { ...tl, text: t }, sel: { kind: 'text', id: right.id } })
    } else if (sel.kind === 'overlay') {
      const i = tl.overlay.findIndex((x) => x.id === sel.id)
      const c = tl.overlay[i]
      const local = playhead - c.start
      if (local <= 0.05 || local >= c.dur - 0.05) { set({ toast: 'Move o cursor para dentro do clip' }); return }
      get().snapshot()
      const left: OClip = { ...c, dur: local, fadeOut: 0.2 }
      const right: OClip = { ...c, id: uid(), start: playhead, dur: c.dur - local, srcIn: c.srcIn + local * c.speed, fadeIn: 0.2 }
      const o = [...tl.overlay]
      o.splice(i, 1, left, right)
      set({ tl: { ...tl, overlay: o }, sel: { kind: 'overlay', id: right.id } })
    }
  },

  removeClip: (kind, id) => {
    get().snapshot()
    set((st) => {
      const tl = st.tl
      if (kind === 'video') return { tl: { ...tl, video: tl.video.filter((c) => c.id !== id) }, sel: null }
      if (kind === 'audio') return { tl: { ...tl, audio: tl.audio.filter((c) => c.id !== id) }, sel: null }
      if (kind === 'overlay') return { tl: { ...tl, overlay: tl.overlay.filter((c) => c.id !== id) }, sel: null }
      return { tl: { ...tl, text: tl.text.filter((c) => c.id !== id) }, sel: null }
    })
  },

  duplicateClip: (kind, id) => {
    get().snapshot()
    set((st) => {
      const tl = st.tl
      if (kind === 'video') {
        const i = tl.video.findIndex((c) => c.id === id)
        if (i < 0) return {}
        const c = { ...tl.video[i], id: uid() }
        const v = [...tl.video]
        v.splice(i + 1, 0, c)
        return { tl: { ...tl, video: v }, sel: { kind: 'video', id: c.id } }
      }
      if (kind === 'audio') {
        const c = tl.audio.find((x) => x.id === id)
        if (!c) return {}
        const n = { ...c, id: uid(), start: c.start + c.dur }
        return { tl: { ...tl, audio: [...tl.audio, n] }, sel: { kind: 'audio', id: n.id } }
      }
      if (kind === 'overlay') {
        const c = tl.overlay.find((x) => x.id === id)
        if (!c) return {}
        const n = { ...c, id: uid(), start: c.start + c.dur }
        return { tl: { ...tl, overlay: [...tl.overlay, n] }, sel: { kind: 'overlay', id: n.id } }
      }
      const c = tl.text.find((x) => x.id === id)
      if (!c) return {}
      const n = { ...c, id: uid(), start: c.start + c.dur }
      return { tl: { ...tl, text: [...tl.text, n] }, sel: { kind: 'text', id: n.id } }
    })
  },

  undo: () => {
    const { past, tl, future } = get()
    if (!past.length) return
    const prev = past[past.length - 1]
    set({ tl: prev, past: past.slice(0, -1), future: [...future, cloneTL(tl)], sel: null })
  },

  redo: () => {
    const { future, tl, past } = get()
    if (!future.length) return
    const nx = future[future.length - 1]
    set({ tl: nx, future: future.slice(0, -1), past: [...past, cloneTL(tl)], sel: null })
  },
}))
