async function j<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, init)
  if (!r.ok) {
    let msg = `${r.status}`
    try {
      const e = await r.json()
      msg = e.detail || msg
    } catch { /* ignora */ }
    throw new Error(msg)
  }
  return r.json() as Promise<T>
}

export const api = {
  health: () => j<{ ok: boolean }>('/api/health'),
  listMedia: () => j<import('./types').Asset[]>('/api/media'),
  upload: (f: File, onProgress?: (p: number) => void) =>
    new Promise<import('./types').Asset>((resolve, reject) => {
      const fd = new FormData()
      fd.append('file', f)
      const xhr = new XMLHttpRequest()
      xhr.open('POST', '/api/media')
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total)
      }
      xhr.onload = () => {
        try {
          resolve(JSON.parse(xhr.responseText))
        } catch {
          reject(new Error('Falha ao importar ' + f.name))
        }
      }
      xhr.onerror = () => reject(new Error('Erro de rede ao importar ' + f.name))
      xhr.send(fd)
    }),
  removeMedia: (id: string) => j<{ ok: boolean }>(`/api/media/${id}`, { method: 'DELETE' }),
  saveProject: (name: string, data: unknown) =>
    j<{ ok: boolean }>('/api/projects/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, data }),
    }),
  loadProject: (name: string) => j<{ timeline: import('./types').Timeline }>(`/api/projects/${name}`),
  listProjects: () => j<string[]>('/api/projects'),
  beginRender: (timeline: unknown, settings: unknown) =>
    j<{ jobId: string; total: number }>('/api/render', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ timeline, settings }),
    }),
  jobStatus: (id: string) =>
    j<{ id: string; status: string; progress: number; url?: string; error?: string; filesize?: number }>(
      `/api/render/${id}`,
    ),
  // ---- VibeCut AI (Fase 5) ----
  aiAnalyze: (assetId: string) =>
    j<{ assetId: string; duration: number; scenes: number[]; silences: { start: number; end: number }[]; audioLevel: number | null; suggestedCuts: { type: string; start: number; end: number; dur: number; razao: string }[] }>(
      '/api/ai/analyze',
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ assetId }) },
    ),
  aiCommand: (payload: {
    timeline: unknown; text: string; analysis?: unknown; segments?: unknown[];
    subtitleStyle?: unknown; musicAsset?: unknown; useLLM?: boolean;
  }) =>
    j<{ timeline: import('./types').Timeline; ops: unknown[]; changes: string[]; source: string; detail?: string[] }>(
      '/api/ai/command',
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) },
    ),
  aiTranscribe: (assetId: string, language?: string | null, modelSize = 'small') =>
    j<{ language: string; segments: { start: number; end: number; text: string; words?: { w: string; start: number; end: number }[] }[] }>(
      '/api/ai/transcribe',
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ assetId, language, modelSize }) },
    ),
  aiTranslate: (texts: string[], fromLang: string, toLang: string) =>
    j<{ translations: string[]; from: string; to: string }>('/api/ai/translate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ texts, fromLang, toLang }),
    }),

  // ---- biblioteca de efeitos sonoros ----
  listSfx: () =>
    j<{ name: string; file: string; url: string; duration: number; category: string; imported: string | null }[]>('/api/sfx'),
  importSfx: (name: string) =>
    j<import('./types').Asset>(`/api/sfx/import/${encodeURIComponent(name)}`, { method: 'POST' }),
  listTemplates: () =>
    j<{ id: string; emoji: string; name: string; desc: string; fields: string[] }[]>('/api/templates'),
  applyTemplate: (template: string, assetIds: string[], params: Record<string, unknown>) =>
    j<{ template: string; timeline: import('./types').Timeline; changes: string[] }>(
      '/api/templates/apply',
      { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ template, assetIds, params }) },
    ),
  uploadSfx: (file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return j<{ ok: boolean; name: string }>('/api/sfx/upload', { method: 'POST', body: fd })
  },

  // ---- estabilização de vídeo (vidstab 2-passes) ----
  stabAnalyze: (aid: string, strength: 'baixa' | 'media' | 'alta') =>
    j<{ ok: boolean; enabled: boolean; strength?: string }>(`/api/media/${aid}/stab`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ strength }),
    }),
  stabOff: (aid: string) =>
    j<{ ok: boolean; enabled: boolean }>(`/api/media/${aid}/stab`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ off: true }),
    }),

  // ---- narração com vozes PT-PT (personagens) ----
  listVoices: () =>
    j<{ voices: { id: string; name: string; desc: string; gender: string; age: string }[] }>(
      '/api/voices',
    ),
  narrateVoice: (payload: {
    text: string; voiceId: string; translateTo?: string | null;
    translateFrom?: string; addToProject?: boolean;
  }) =>
    j<{ asset: import('./types').Asset & { voice: string }; duration: number;
       text: string; translated: boolean; addedToProject: boolean }>(
      '/api/voices/narrate',
      { method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload) },
    ),

  // ---- legendas SRT/VTT + ducking (Fase 8) ----
  subtitlesSrt: async () => {
    const r = await fetch('/api/agent/subtitles/srt')
    if (!r.ok) throw new Error(await errText(r))
    return r.text()
  },
  subtitlesVtt: async () => {
    const r = await fetch('/api/agent/subtitles/vtt')
    if (!r.ok) throw new Error(await errText(r))
    return r.text()
  },
  subtitlesImport: (srt: string, preset?: string) =>
    j<{ imported: number; note: string }>('/api/agent/subtitles/import', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ srt, preset }),
    }),
  ducking: (enable: boolean) =>
    j<{ note: string }>('/api/agent/ducking', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enable }),
    }),
}

async function errText(r: Response): Promise<string> {
  try {
    const e = await r.json()
    return e.detail || `${r.status}`
  } catch {
    return `${r.status}`
  }
}

/** Descarrega texto (SRT/VTT) como ficheiro. */
export function downloadText(text: string, filename: string, mime = 'text/plain') {
  const blob = new Blob([text], { type: `${mime};charset=utf-8` })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = filename
  a.click()
  URL.revokeObjectURL(a.href)
}
