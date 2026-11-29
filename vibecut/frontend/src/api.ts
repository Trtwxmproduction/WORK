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
}
