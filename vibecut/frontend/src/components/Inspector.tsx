import { useState } from 'react'
import { useStore } from '../store'
import { api } from '../api'
import { FILTER_PRESETS, filterString } from './Preview'
import { TClip, VClip, AClip, OClip } from '../types'
import { BeautySliders } from './BeautyPanel'

const FONTS = ['SF Pro Display', 'SF Pro Rounded', 'New York', 'Montserrat', 'Poppins ExtraBold', 'Bebas Neue', 'Arial', 'Impact', 'Georgia', 'Verdana', 'Trebuchet MS', 'Courier New']

/** Curvas de cor — mesmos nomes do backend (CURVE_PRESETS). */
const CURVES: [string, string][] = [
  ['', '— Nenhuma —'],
  ['curvaS', 'Curva S (pop)'],
  ['fade', 'Fade suave (leitoso)'],
  ['contraste', 'Contraste suave'],
  ['sombraLift', 'Sombras levantadas'],
  ['log', '🎞 LOG → Rec.709 (cor real)'],
]

/** Todas as transições xfade do FFmpeg (backend: XFADES). */
export const TRANSITIONS: [string, string][] = [
  ['none', '✂ Corte seco'],
  ['fade', '↔ Crossfade'],
  ['fadeblack', '◼ Fade a preto'],
  ['fadewhite', '◻ Fade a branco'],
  ['fadefast', '⚡ Fade rápido'],
  ['fadeslow', '🐢 Fade lento'],
  ['fadegrays', '🌫 Dissolver a cinza'],
  ['dissolve', '◌ Dissolver'],
  ['wipeleft', 'Cortina ←'], ['wiperight', 'Cortina →'],
  ['wipeup', 'Cortina ↑'], ['wipedown', 'Cortina ↓'],
  ['wipetl', 'Cortina diag ↖'], ['wipetr', 'Cortina diag ↗'],
  ['wipebl', 'Cortina diag ↙'], ['wipebr', 'Cortina diag ↘'],
  ['slideleft', 'Empurrar ←'], ['slideright', 'Empurrar →'],
  ['slideup', 'Empurrar ↑'], ['slidedown', 'Empurrar ↓'],
  ['coverleft', 'Cobrir ←'], ['coverright', 'Cobrir →'],
  ['coverup', 'Cobrir ↑'], ['coverdown', 'Cobrir ↓'],
  ['revealleft', 'Revelar ←'], ['revealright', 'Revelar →'],
  ['revealup', 'Revelar ↑'], ['revealdown', 'Revelar ↓'],
  ['circleopen', '⭕ Círculo abre'], ['circleclose', '⭕ Círculo fecha'],
  ['circlecrop', 'Círculo recorte'], ['rectcrop', 'Retângulo recorte'],
  ['radial', 'Radial'], ['zoomin', '🔍 Zoom'],
  ['smoothleft', 'Suave ←'], ['smoothright', 'Suave →'],
  ['smoothup', 'Suave ↑'], ['smoothdown', 'Suave ↓'],
  ['horzopen', 'Abrir horizontal'], ['horzclose', 'Fechar horizontal'],
  ['vertopen', 'Abrir vertical'], ['vertclose', 'Fechar vertical'],
  ['diagtl', 'Diagonal ↖'], ['diagtr', 'Diagonal ↗'],
  ['diagbl', 'Diagonal ↙'], ['diagbr', 'Diagonal ↘'],
  ['hlslice', 'Fatias ←'], ['hrslice', 'Fatias →'],
  ['vuslice', 'Fatias ↑'], ['vdslice', 'Fatias ↓'],
  ['squeezeh', 'Comprimir horizontal'], ['squeezev', 'Comprimir vertical'],
  ['pixelize', '🟦 Pixelizar'], ['hblur', 'Desfoque'],
  ['distance', 'Distância'],
  ['hlwind', 'Vento ←'], ['hrwind', 'Vento →'],
  ['vuwind', 'Vento ↑'], ['vdwind', 'Vento ↓'],
]

const TEXT_STYLES: Record<string, { label: string; p: Partial<TClip> }> = {
  normal: { label: 'Normal', p: { color: '#ffffff', bg: false, bold: true, italic: false, size: 56 } },
  cinema: { label: '🎬 Cinema', p: { color: '#f5efe0', bg: false, bold: true, italic: false, size: 60, fadeIn: 0.5, fadeOut: 0.5, animIn: 'slide' } },
  pop: { label: '💥 Pop', p: { color: '#ffd23e', bg: true, bgColor: '#0b2a4a', bgAlpha: 0.55, bold: true, size: 64, animIn: 'pop', fadeIn: 0.35, fadeOut: 0.3 } },
  barra: { label: '📰 Barra inferior', p: { color: '#ffffff', bg: true, bgColor: '#000000', bgAlpha: 0.55, bold: false, size: 44, y: 0.88, animIn: 'slide', fadeIn: 0.4, fadeOut: 0.35 } },
  elegante: { label: '✒ Elegante', p: { color: '#e8d9a0', bg: false, bold: false, italic: true, font: 'Georgia', size: 58, fadeIn: 0.7, fadeOut: 0.7 } },
  destaque: { label: '🟡 Destaque', p: { color: '#0b0b0b', bg: true, bgColor: '#ffd23e', bgAlpha: 0.95, bold: true, size: 58, animIn: 'pop', fadeIn: 0.3 } },
  tiktokgold: { label: '💰 TikTok Gold', p: { color: '#ffe23e', bg: true, bgColor: '#0b0b0b', bgAlpha: 0.75, bold: true, font: 'Poppins ExtraBold', size: 64, animIn: 'pop', fadeIn: 0.25, fadeOut: 0.2 } },
  impacto: { label: '⚡ Título Impacto', p: { color: '#ffffff', bg: false, bold: true, font: 'Bebas Neue', size: 88, y: 0.42, animIn: 'slide', fadeIn: 0.4, fadeOut: 0.35 } },
  legenda: { label: '💬 Legenda limpa', p: { color: '#ffffff', bg: true, bgColor: '#0b0b0b', bgAlpha: 0.55, bold: true, font: 'Montserrat', size: 46, y: 0.85, animIn: 'slide', fadeIn: 0.15, fadeOut: 0.15 } },
  // ---- Apple + Liquid Glass ----
  appleGlass: { label: '🫧 Liquid Glass', p: { color: '#ffffff', bg: true, glass: true, bgColor: '#1c1c1e', bgAlpha: 0.28, bgRadius: 16, borderColor: '#ffffff', borderAlpha: 0.45, bold: false, font: 'SF Pro Display', size: 46, y: 0.85, animIn: 'pop', fadeIn: 0.3, fadeOut: 0.3 } },
  appleSF: { label: ' Apple SF', p: { color: '#ffffff', bg: true, glass: true, bgColor: '#1c1c1e', bgAlpha: 0.38, bgRadius: 12, borderColor: '#ffffff', borderAlpha: 0.3, bold: false, font: 'SF Pro Display', size: 44, y: 0.86, animIn: 'slide', fadeIn: 0.2, fadeOut: 0.2 } },
  appleRounded: { label: '⭕ SF Rounded', p: { color: '#f5f5f7', bg: true, glass: true, bgColor: '#1c1c1e', bgAlpha: 0.42, bgRadius: 18, borderColor: '#ffffff', borderAlpha: 0.25, bold: true, font: 'SF Pro Rounded', size: 46, y: 0.86, animIn: 'pop', fadeIn: 0.25, fadeOut: 0.25 } },
  appleTitle: { label: '🅰 Título Apple', p: { color: '#ffffff', bg: false, bold: true, font: 'SF Pro Display', size: 84, y: 0.42, animIn: 'pop', fadeIn: 0.5, fadeOut: 0.5 } },
  maquina: { label: '⌨ Máquina de escrever', p: { color: '#f5f5f7', bg: false, bold: false, font: 'SF Pro Text', size: 48, animIn: 'typewriter', fadeIn: 1.2, fadeOut: 0.3 } },
}

export default function Inspector() {
  const sel = useStore((s) => s.sel)
  const tl = useStore((s) => s.tl)
  const assets = useStore((s) => s.assets)
  const [stabBusy, setStabBusy] = useState(false)

  if (!sel) {
    return (
      <div className="inspector">
        <h3>Projeto</h3>
        <label className="field">
          <span>Proporção</span>
          <select value={tl.aspect} onChange={(e) => useStore.getState().setAspect(e.target.value as any)}
            aria-label="Proporção do projeto" data-testid="inspector-aspect">
            <option value="16:9">16:9 — YouTube</option>
            <option value="9:16">9:16 — Reels/TikTok</option>
            <option value="1:1">1:1 — Quadrado</option>
            <option value="4:5">4:5 — Instagram</option>
          </select>
        </label>
        <p className="hint">Seleciona um clip na linha do tempo para editar velocidade, volume, filtros, animações e transições.</p>
      </div>
    )
  }

  const assetOf = (id: string) => assets.find((a) => a.id === id)

  if (sel.kind === 'video') {
    const c = tl.video.find((x) => x.id === sel.id) as VClip | undefined
    if (!c) return null
    const asset = assetOf(c.assetId)
    const filters = (c as any).filters || {}
    const setF = (k: string, v: number) =>
      useStore.getState().patchClip('video', c.id, { filters: { ...filters, [k]: v } } as any, false)
    return (
      <div className="inspector">
        <h3>🎬 {asset?.name || 'vídeo'}</h3>

        <Row label={`Velocidade: ${c.speed.toFixed(2)}×`}>
          <input type="range" min={0.25} max={4} step={0.05} value={c.speed}
            onChange={(e) => useStore.getState().patchClip('video', c.id, { speed: +e.target.value }, false)}
            aria-label="Velocidade do clip" data-testid="inspector-speed" />
        </Row>
        <div className="btnrow">
          {[0.5, 1, 1.5, 2].map((sp) => (
            <button key={sp} className={`btn tiny ${c.speed === sp ? 'active' : ''}`}
              onClick={() => useStore.getState().patchClip('video', c.id, { speed: sp })}>{sp}×</button>
          ))}
        </div>

        <Row label={`Volume: ${Math.round(c.volume * 100)}%`}>
          <input type="range" min={0} max={1.5} step={0.05} value={c.volume}
            onChange={(e) => useStore.getState().patchClip('video', c.id, { volume: +e.target.value }, false)}
            aria-label="Volume do clip" data-testid="inspector-volume" />
        </Row>
        <label className="chk">
          <input type="checkbox" checked={c.muted}
            onChange={(e) => useStore.getState().patchClip('video', c.id, { muted: e.target.checked })}
            aria-label="Silenciar clip" data-testid="inspector-muted" />
          Silenciar
        </label>

        <Row label={`Fade entrada: ${c.fadeIn.toFixed(1)}s`}>
          <input type="range" min={0} max={2} step={0.1} value={c.fadeIn}
            onChange={(e) => useStore.getState().patchClip('video', c.id, { fadeIn: +e.target.value }, false)} />
        </Row>
        <Row label={`Fade saída: ${c.fadeOut.toFixed(1)}s`}>
          <input type="range" min={0} max={2} step={0.1} value={c.fadeOut}
            onChange={(e) => useStore.getState().patchClip('video', c.id, { fadeOut: +e.target.value }, false)} />
        </Row>

        <h4>Animações (motion graphics)</h4>
        <label className="field"><span>Entrada</span>
          <select value={(c as any).animIn || 'none'}
            onChange={(e) => useStore.getState().patchClip('video', c.id, { animIn: e.target.value } as any)}>
            <option value="none">Nenhuma</option>
            <option value="fade">Fade (aparecer)</option>
            <option value="zoom">Zoom (aproximar)</option>
            <option value="slide-left">Deslizar ← </option>
            <option value="slide-right">Deslizar →</option>
            <option value="slide-up">Deslizar ↑</option>
            <option value="slide-down">Deslizar ↓</option>
          </select>
        </label>
        <label className="field"><span>Saída</span>
          <select value={(c as any).animOut || 'none'}
            onChange={(e) => useStore.getState().patchClip('video', c.id, { animOut: e.target.value } as any)}>
            <option value="none">Nenhuma</option>
            <option value="fade">Fade (desaparecer)</option>
            <option value="zoom">Zoom (afastar)</option>
          </select>
        </label>
        <Row label={`Duração da animação: ${((c as any).animDur ?? 0.6).toFixed(1)}s`}>
          <input type="range" min={0.2} max={1.5} step={0.1} value={(c as any).animDur ?? 0.6}
            onChange={(e) => useStore.getState().patchClip('video', c.id, { animDur: +e.target.value } as any, false)} />
        </Row>

        <h4>Filtros de cor</h4>
        <div className="btnrow wrap">
          {Object.entries(FILTER_PRESETS).map(([k, v]) => (
            <button key={k} className={`btn tiny ${JSON.stringify(filters) === JSON.stringify(v.p) ? 'active' : ''}`}
              onClick={() => useStore.getState().patchClip('video', c.id, { filters: v.p } as any)}>
              {v.label}
            </button>
          ))}
        </div>
        <Row label={`Brilho: ${(filters.brightness ?? 0).toFixed(2)}`}>
          <input type="range" min={-0.3} max={0.3} step={0.01} value={filters.brightness ?? 0} onChange={(e) => setF('brightness', +e.target.value)} />
        </Row>
        <Row label={`Contraste: ${(filters.contrast ?? 1).toFixed(2)}`}>
          <input type="range" min={0.5} max={1.6} step={0.01} value={filters.contrast ?? 1} onChange={(e) => setF('contrast', +e.target.value)} />
        </Row>
        <Row label={`Saturação: ${(filters.saturation ?? 1).toFixed(2)}`}>
          <input type="range" min={0} max={2} step={0.01} value={filters.saturation ?? 1} onChange={(e) => setF('saturation', +e.target.value)} />
        </Row>
        <Row label={`Matiz: ${filters.hue ?? 0}°`}>
          <input type="range" min={-30} max={30} step={1} value={filters.hue ?? 0} onChange={(e) => setF('hue', +e.target.value)} />
        </Row>

        <h4>Direção</h4>
        <div className="btnrow">
          <button className={`btn tiny ${!c.reverse ? 'active' : ''}`}
            onClick={() => useStore.getState().patchClip('video', c.id, { reverse: false } as any)}>
            ▶ Para a frente
          </button>
          <button className={`btn tiny ${c.reverse ? 'active' : ''}`}
            onClick={() => useStore.getState().patchClip('video', c.id, { reverse: true } as any)}>
            ◀◀ Reverso (para trás)
          </button>
        </div>
        <h4>🎥 Estabilização</h4>
        {!!(c as any).stab && (
          <div className="stab-on">✅ Ativa — força {(c as any).stab}</div>
        )}
        <div className="btnrow">
          {(['baixa', 'media', 'alta'] as const).map((s) => (
            <button key={s} className="btn tiny" disabled={stabBusy}
              onClick={async () => {
                setStabBusy(true)
                try {
                  await api.stabAnalyze((c as any).assetId, s)
                  useStore.getState().patchClip('video', c.id, { stab: s } as any)
                } catch (e) {
                  alert('Análise de estabilização falhou: ' + (e as Error).message)
                } finally {
                  setStabBusy(false)
                }
              }}>
              {s === 'baixa' ? 'Baixa' : s === 'media' ? 'Média' : 'Alta'}
            </button>
          ))}
        </div>
        <div className="btnrow">
          <button className="btn tiny" disabled={stabBusy || !(c as any).stab}
            onClick={async () => {
              setStabBusy(true)
              try {
                await api.stabOff((c as any).assetId)
                useStore.getState().patchClip('video', c.id, { stab: null } as any)
              } finally {
                setStabBusy(false)
              }
            }}>
            Desativar
          </button>
        </div>
        {stabBusy && <div className="hint">⏳ A analisar tremores (pode demorar)…</div>}
        <div className="hint">Corrige tremores da câmara (vidstab 2-passes). O preview mostra o original — o export fica estabilizado.</div>

        <h4>🎨 Cor pro</h4>
        <label className="field"><span>Curva</span>
          <select value={filters.curve || ''}
            onChange={(e) => setF('curve', e.target.value as any)}>
            {CURVES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </label>
        <Row label={`Sombras: ${Math.round(filters.shadows ?? 0)}`}>
          <input type="range" min={-100} max={100} step={1} value={filters.shadows ?? 0} onChange={(e) => setF('shadows', +e.target.value)} />
        </Row>
        <Row label={`Meios-tons: ${Math.round(filters.mids ?? 0)}`}>
          <input type="range" min={-100} max={100} step={1} value={filters.mids ?? 0} onChange={(e) => setF('mids', +e.target.value)} />
        </Row>
        <Row label={`Realces: ${Math.round(filters.highlights ?? 0)}`}>
          <input type="range" min={-100} max={100} step={1} value={filters.highlights ?? 0} onChange={(e) => setF('highlights', +e.target.value)} />
        </Row>
        <Row label={`Temperatura: ${Math.round(filters.temperature ?? 0)}`}>
          <input type="range" min={-100} max={100} step={1} value={filters.temperature ?? 0} onChange={(e) => setF('temperature', +e.target.value)} />
        </Row>
        <Row label={`Tinte (verde ↔ magenta): ${Math.round(filters.tint ?? 0)}`}>
          <input type="range" min={-100} max={100} step={1} value={filters.tint ?? 0} onChange={(e) => setF('tint', +e.target.value)} />
        </Row>
        <label className="chk">
          <input type="checkbox" checked={!!filters.autoWB}
            onChange={(e) => setF('autoWB', e.target.checked ? 1 : 0)} />
          Balanço de brancos automático (gray-world)
        </label>
        <Row label={`Remoção de ruído de vídeo: ${Math.round((filters.vDenoise ?? 0) * 100)}%`}>
          <input type="range" min={0} max={1} step={0.05} value={filters.vDenoise ?? 0} onChange={(e) => setF('vDenoise', +e.target.value)} />
        </Row>
        <h4>💄 Beleza (pele e rosto)</h4>
        <BeautySliders clip={c} />
        <h4>Nitidez e grão</h4>
        <Row label={`🎞 Nitidez: ${Math.round(filters.sharpness ?? 0)}`}>
          <input type="range" min={0} max={100} step={1} value={filters.sharpness ?? 0}
            onChange={(e) => setF('sharpness', +e.target.value)}
            aria-label="Nitidez do vídeo (unsharp)" data-testid="filter-sharpness" />
        </Row>
        <Row label={`Grão de filme: ${Math.round(filters.grain ?? 0)}`}>
          <input type="range" min={0} max={100} step={1} value={filters.grain ?? 0}
            onChange={(e) => setF('grain', +e.target.value)}
            aria-label="Grão de filme" data-testid="filter-grain" />
        </Row>
        <label className="chk">
          <input type="checkbox" checked={!!(c as any).denoise}
            onChange={(e) => useStore.getState().patchClip('video', c.id, { denoise: e.target.checked } as any)} />
          Remover ruído do áudio deste clip
        </label>

        <h4>Transição (para o clip seguinte)</h4>
        <label className="field"><span>Tipo</span>
          <select value={c.transition.type}
            onChange={(e) => useStore.getState().patchClip('video', c.id, { transition: { ...c.transition, type: e.target.value as any } })}>
            {TRANSITIONS.map(([v2, l]) => <option key={v2} value={v2}>{l}</option>)}
          </select>
        </label>
        {c.transition.type !== 'none' && (
          <Row label={`Duração: ${c.transition.dur.toFixed(1)}s`}>
            <input type="range" min={0.2} max={2} step={0.1} value={c.transition.dur}
              onChange={(e) => useStore.getState().patchClip('video', c.id, { transition: { ...c.transition, dur: +e.target.value } })} />
          </Row>
        )}
        <label className="field"><span>Enquadramento</span>
          <select value={c.fit} onChange={(e) => useStore.getState().patchClip('video', c.id, { fit: e.target.value as any })}>
            <option value="cover">Preencher (corta)</option>
            <option value="contain">Caber (barras)</option>
          </select>
        </label>

        {(() => {
          const rt = (c.retouch ||= { strength: 0, x: 0.5, y: 0.35, r: 0.3 })
          const setR = (k: 'strength' | 'x' | 'y' | 'r', v: number) =>
            useStore.getState().patchClip('video', c.id, { retouch: { ...rt, [k]: v } }, false)
          return (
            <>
              <h4>✨ Retoque de pele</h4>
              <p className="hint">Coloca a zona sobre o rosto. Suaviza a pele mantendo olhos/boca com intensidade baixa.</p>
              <Row label={`Suavização: ${Math.round(rt.strength * 100)}%`}>
                <input type="range" min={0} max={1} step={0.05} value={rt.strength}
                  onChange={(e) => setR('strength', +e.target.value)} />
              </Row>
              {rt.strength > 0 && (
                <>
                  <Row label={`Zona X: ${Math.round(rt.x * 100)}%`}>
                    <input type="range" min={0} max={1} step={0.02} value={rt.x}
                      onChange={(e) => setR('x', +e.target.value)} />
                  </Row>
                  <Row label={`Zona Y: ${Math.round(rt.y * 100)}%`}>
                    <input type="range" min={0} max={1} step={0.02} value={rt.y}
                      onChange={(e) => setR('y', +e.target.value)} />
                  </Row>
                  <Row label={`Tamanho: ${Math.round(rt.r * 100)}%`}>
                    <input type="range" min={0.05} max={0.9} step={0.02} value={rt.r}
                      onChange={(e) => setR('r', +e.target.value)} />
                  </Row>
                </>
              )}
            </>
          )
        })()}

        <div className="btnrow">
          <button className="btn" onClick={() => useStore.getState().moveVideoClip(c.id, -1)}>← Mover</button>
          <button className="btn" onClick={() => useStore.getState().moveVideoClip(c.id, 1)}>Mover →</button>
        </div>
        <div className="filter-preview-note">Pré-visualização: {filterString(filters)}{c.retouch && c.retouch.strength > 0 ? ' · ✨ retoque ON' : ''}</div>
      </div>
    )
  }

  if (sel.kind === 'audio') {
    const c = tl.audio.find((x) => x.id === sel.id) as AClip | undefined
    if (!c) return null
    const asset = assetOf(c.assetId)
    return (
      <div className="inspector">
        <h3>🎵 {asset?.name || 'áudio'}</h3>
        <Row label={`Volume: ${Math.round(c.volume * 100)}%`}>
          <input type="range" min={0} max={1.5} step={0.05} value={c.volume}
            onChange={(e) => useStore.getState().patchClip('audio', c.id, { volume: +e.target.value }, false)} />
        </Row>
        <Row label={`Velocidade: ${c.speed.toFixed(2)}×`}>
          <input type="range" min={0.25} max={4} step={0.05} value={c.speed}
            onChange={(e) => useStore.getState().patchClip('audio', c.id, { speed: +e.target.value }, false)} />
        </Row>
        <Row label={`Fade entrada: ${c.fadeIn.toFixed(1)}s`}>
          <input type="range" min={0} max={3} step={0.1} value={c.fadeIn}
            onChange={(e) => useStore.getState().patchClip('audio', c.id, { fadeIn: +e.target.value }, false)} />
        </Row>
        <Row label={`Fade saída: ${c.fadeOut.toFixed(1)}s`}>
          <input type="range" min={0} max={3} step={0.1} value={c.fadeOut}
            onChange={(e) => useStore.getState().patchClip('audio', c.id, { fadeOut: +e.target.value }, false)} />
        </Row>
        <label className="chk" data-testid="audio-duck-wrap">
          <input type="checkbox" data-testid="audio-duck" aria-label="Ducking automático — baixa a música quando há fala"
            checked={!!(c as any).duck}
            onChange={(e) => useStore.getState().patchClip('audio', c.id, { duck: e.target.checked } as any)} />
          🎚 Ducking automático (baixa com a fala)
        </label>
      </div>
    )
  }

  if (sel.kind === 'overlay') {
    const c = tl.overlay.find((x) => x.id === sel.id) as OClip | undefined
    if (!c) return null
    const asset = assetOf(c.assetId)
    return (
      <div className="inspector">
        <h3>📌 {asset?.name || 'sobreposição'}</h3>
        <Row label={`Escala: ${Math.round(c.scale * 100)}%`}>
          <input type="range" min={0.05} max={1} step={0.05} value={c.scale}
            onChange={(e) => useStore.getState().patchClip('overlay', c.id, { scale: +e.target.value }, false)}
            aria-label="Escala da sobreposição" data-testid="overlay-scale" />
        </Row>
        <Row label={`Posição X: ${Math.round(c.x * 100)}%`}>
          <input type="range" min={0} max={1} step={0.01} value={c.x}
            onChange={(e) => useStore.getState().patchClip('overlay', c.id, { x: +e.target.value }, false)}
            aria-label="Posição horizontal da sobreposição" data-testid="overlay-x" />
        </Row>
        <Row label={`Posição Y: ${Math.round(c.y * 100)}%`}>
          <input type="range" min={0} max={1} step={0.01} value={c.y}
            onChange={(e) => useStore.getState().patchClip('overlay', c.id, { y: +e.target.value }, false)}
            aria-label="Posição vertical da sobreposição" data-testid="overlay-y" />
        </Row>
        <label className="chk" data-testid="overlay-muted-wrap">
          <input type="checkbox" data-testid="overlay-muted" aria-label="Silenciar áudio da sobreposição"
            checked={c.muted}
            onChange={(e) => useStore.getState().patchClip('overlay', c.id, { muted: e.target.checked })} />
          🔇 Silenciar áudio do overlay
        </label>
        {!c.muted && (
          <Row label={`Volume: ${Math.round(c.volume * 100)}%`}>
            <input type="range" min={0} max={1.5} step={0.05} value={c.volume}
              onChange={(e) => useStore.getState().patchClip('overlay', c.id, { volume: +e.target.value }, false)}
              aria-label="Volume da sobreposição" data-testid="overlay-volume" />
          </Row>
        )}
        <label className="chk" data-testid="overlay-chroma-wrap">
          <input type="checkbox" data-testid="overlay-chroma" aria-label="Chroma key — remover fundo verde"
            checked={!!c.chroma}
            onChange={(e) => useStore.getState().patchClip('overlay', c.id, {
              chroma: e.target.checked ? { color: '#00b140', similarity: 0.2, blend: 0.1 } : null,
            } as any)} />
          🟢 Chroma key (fundo verde)
        </label>
        {c.chroma && (
          <>
            <label className="field"><span>Cor do fundo</span>
              <input type="color" data-testid="overlay-chroma-color" aria-label="Cor do fundo para remover"
                value={c.chroma.color}
                onChange={(e) => useStore.getState().patchClip('overlay', c.id, {
                  chroma: { ...c.chroma!, color: e.target.value },
                } as any)} />
            </label>
            <Row label={`Tolerância: ${c.chroma.similarity.toFixed(2)}`}>
              <input type="range" min={0.01} max={1} step={0.01} value={c.chroma.similarity}
                onChange={(e) => useStore.getState().patchClip('overlay', c.id, {
                  chroma: { ...c.chroma!, similarity: +e.target.value },
                } as any)} aria-label="Tolerância do chroma key" data-testid="overlay-chroma-similarity" />
            </Row>
            <Row label={`Suavização: ${c.chroma.blend.toFixed(2)}`}>
              <input type="range" min={0} max={1} step={0.01} value={c.chroma.blend}
                onChange={(e) => useStore.getState().patchClip('overlay', c.id, {
                  chroma: { ...c.chroma!, blend: +e.target.value },
                } as any)} aria-label="Suavização da borda do chroma key" data-testid="overlay-chroma-blend" />
            </Row>
          </>
        )}
        <Row label={`Fade entrada: ${c.fadeIn.toFixed(1)}s`}>
          <input type="range" min={0} max={3} step={0.1} value={c.fadeIn}
            onChange={(e) => useStore.getState().patchClip('overlay', c.id, { fadeIn: +e.target.value }, false)}
            aria-label="Fade de entrada da sobreposição" />
        </Row>
        <Row label={`Fade saída: ${c.fadeOut.toFixed(1)}s`}>
          <input type="range" min={0} max={3} step={0.1} value={c.fadeOut}
            onChange={(e) => useStore.getState().patchClip('overlay', c.id, { fadeOut: +e.target.value }, false)}
            aria-label="Fade de saída da sobreposição" />
        </Row>
      </div>
    )
  }

  const c = tl.text.find((x) => x.id === sel.id) as TClip | undefined
  if (!c) return null
  return (
    <div className="inspector">
      <h3>🅣 Texto</h3>
      <label className="field"><span>Texto</span>
        <textarea rows={3} value={c.text}
          onChange={(e) => useStore.getState().patchClip('text', c.id, { text: e.target.value }, false)} />
      </label>
      <h4>Estilos rápidos</h4>
      <div className="btnrow wrap">
        {Object.entries(TEXT_STYLES).map(([k, v]) => (
          <button key={k} className="btn tiny" onClick={() => useStore.getState().patchClip('text', c.id, v.p as any)}>{v.label}</button>
        ))}
      </div>
      <label className="field"><span>Fonte</span>
        <select value={c.font} onChange={(e) => useStore.getState().patchClip('text', c.id, { font: e.target.value })}>
          {FONTS.map((f) => <option key={f}>{f}</option>)}
        </select>
      </label>
      <Row label={`Tamanho: ${c.size}`}>
        <input type="range" min={20} max={160} step={2} value={c.size}
          onChange={(e) => useStore.getState().patchClip('text', c.id, { size: +e.target.value }, false)}
          aria-label="Tamanho do texto" data-testid="text-size" />
      </Row>
      <div className="btnrow">
        <button className="btn tiny" data-testid="text-size-down" aria-label="Diminuir tamanho da legenda"
          onClick={() => useStore.getState().patchClip('text', c.id, { size: Math.max(20, c.size - 4) }, false)}>A−</button>
        <button className="btn tiny" data-testid="text-size-up" aria-label="Aumentar tamanho da legenda"
          onClick={() => useStore.getState().patchClip('text', c.id, { size: Math.min(160, c.size + 4) }, false)}>A+</button>
        <span className="hint" style={{ alignSelf: 'center' }}>
          {c.size <= 44 ? 'subtle' : c.size >= 90 ? 'grande' : 'equilibrado'}
        </span>
      </div>
      <div className="btnrow">
        <label className="field"><span>Cor</span>
          <input type="color" value={c.color} onChange={(e) => useStore.getState().patchClip('text', c.id, { color: e.target.value })} />
        </label>
        <label className="chk">
          <input type="checkbox" checked={c.bold} onChange={(e) => useStore.getState().patchClip('text', c.id, { bold: e.target.checked })} /> Negrito
        </label>
        <label className="chk">
          <input type="checkbox" checked={c.italic} onChange={(e) => useStore.getState().patchClip('text', c.id, { italic: e.target.checked })} /> Itálico
        </label>
      </div>
      <label className="chk">
        <input type="checkbox" checked={c.bg} onChange={(e) => useStore.getState().patchClip('text', c.id, { bg: e.target.checked })} /> Fundo
      </label>
      <label className="chk">
        <input type="checkbox" checked={!!c.glass} aria-label="Efeito Liquid Glass"
          data-testid="text-glass"
          onChange={(e) => useStore.getState().patchClip('text', c.id, { glass: e.target.checked, bg: e.target.checked ? true : c.bg })} /> 🫧 Liquid Glass
      </label>
      {c.glass && (
        <Row label={`Arredondamento: ${c.bgRadius ?? 14}px`}>
          <input type="range" min={0} max={40} step={2} value={c.bgRadius ?? 14}
            onChange={(e) => useStore.getState().patchClip('text', c.id, { bgRadius: +e.target.value }, false)} />
        </Row>
      )}
      {c.bg && (
        <div className="btnrow">
          <label className="field"><span>Cor do fundo</span>
            <input type="color" value={c.bgColor} onChange={(e) => useStore.getState().patchClip('text', c.id, { bgColor: e.target.value })} />
          </label>
          <Row label={`Opacidade: ${c.bgAlpha.toFixed(2)}`}>
            <input type="range" min={0} max={1} step={0.05} value={c.bgAlpha}
              onChange={(e) => useStore.getState().patchClip('text', c.id, { bgAlpha: +e.target.value }, false)} />
          </Row>
        </div>
      )}
      <h4>Animação</h4>
      <label className="field"><span>Entrada</span>
        <select value={c.animIn || 'fade'} onChange={(e) => useStore.getState().patchClip('text', c.id, { animIn: e.target.value } as any)} data-testid="text-anim-in" aria-label="Animação de entrada do texto">
          <option value="fade">Fade</option>
          <option value="slide">Deslizar de baixo</option>
          <option value="pop">Pop (saltar)</option>
          <option value="typewriter">Máquina de escrever</option>
          <option value="none">Nenhuma</option>
        </select>
      </label>
      <label className="field"><span>Saída</span>
        <select value={c.animOut || 'fade'} onChange={(e) => useStore.getState().patchClip('text', c.id, { animOut: e.target.value } as any)}>
          <option value="fade">Fade</option>
          <option value="slide">Deslizar para cima</option>
        </select>
      </label>
      <Row label={`Posição X: ${Math.round(c.x * 100)}%`}>
        <input type="range" min={0.1} max={0.9} step={0.01} value={c.x}
          onChange={(e) => useStore.getState().patchClip('text', c.id, { x: +e.target.value }, false)} />
      </Row>
      <Row label={`Posição Y: ${Math.round(c.y * 100)}%`}>
        <input type="range" min={0.05} max={0.95} step={0.01} value={c.y}
          onChange={(e) => useStore.getState().patchClip('text', c.id, { y: +e.target.value }, false)} />
      </Row>
      <Row label={`Fade entrada: ${c.fadeIn.toFixed(1)}s`}>
        <input type="range" min={0} max={2} step={0.1} value={c.fadeIn}
          onChange={(e) => useStore.getState().patchClip('text', c.id, { fadeIn: +e.target.value }, false)} />
      </Row>
      <Row label={`Fade saída: ${c.fadeOut.toFixed(1)}s`}>
        <input type="range" min={0} max={2} step={0.1} value={c.fadeOut}
          onChange={(e) => useStore.getState().patchClip('text', c.id, { fadeOut: +e.target.value }, false)} />
      </Row>
    </div>
  )
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
    </label>
  )
}
