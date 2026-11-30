import { useStore } from './store'
import { TClip, uid } from './types'

/**
 * Templates editoriais 9:16 (moda) — 50 motion graphics originais VibeCut.
 * Cada template aplica operações reais na timeline (com undo) e devolve
 * uma lista de alterações para mostrar ao utilizador.
 * Cores: preto, branco e azul gelo. Fontes incluídas no editor.
 */

export type FashionCat = 'titulos' | 'transicoes' | 'grafismos' | 'detalhes' | 'final'

export const FASHION_CATS: [FashionCat, string][] = [
  ['titulos', '🔤 Títulos'],
  ['transicoes', '🌀 Transições'],
  ['grafismos', '📐 Grafismos'],
  ['detalhes', '💎 Detalhes'],
  ['final', '🎬 Ritmo e final'],
]

const BRANCO = '#ffffff'
const GELO = '#bfe3ff'

function st() { return useStore.getState() }

/** Clip de texto editorial no playhead, com margens seguras. */
function addT(p: Partial<TClip>): TClip {
  const s = st()
  const c: TClip = {
    id: uid(), kind: 'text', text: '',
    start: Math.round(s.playhead * 10) / 10, dur: 4,
    x: 0.5, y: 0.82, size: 56, color: BRANCO, bg: false,
    bgColor: '#000000', bgAlpha: 0.45, bold: true, italic: false,
    font: 'Bebas Neue', fadeIn: 0.4, fadeOut: 0.4,
    animIn: 'fade', animOut: 'fade',
    ...p,
  }
  useStore.setState({ tl: { ...s.tl, text: [...s.tl.text, c] }, sel: { kind: 'text', id: c.id } })
  return c
}

/** Clip de vídeo selecionado (ou o último) — para transições e animações. */
function selV() {
  const s = st()
  const v = s.tl.video
  if (s.sel?.kind === 'video') return v.find((c) => c.id === s.sel!.id) || v[v.length - 1]
  return v[v.length - 1]
}

function setTrans(type: string, dur: number, nota: string): string[] {
  const v = selV()
  if (!v) return ['⚠️ Precisas de pelo menos um clip de vídeo na timeline.']
  st().patchClip('video', v.id, { transition: { type: type as never, dur } })
  return [`🌀 Transição "${nota}" aplicada ao clip ${v.id.slice(0, 5)} (${dur.toFixed(2)}s)`]
}

function setAnim(field: 'animIn' | 'animOut' | 'animDur', val: string | number): string[] {
  const v = selV()
  if (!v) return ['⚠️ Precisas de pelo menos um clip de vídeo na timeline.']
  st().patchClip('video', v.id, { [field]: val })
  return [`🎥 Animação ${field} = ${val} no clip ${v.id.slice(0, 5)}`]
}

export type FashionTpl = {
  id: string
  n: number
  cat: FashionCat
  name: string
  desc: string
  apply: () => string[]
}

export const FASHION_TPLS: FashionTpl[] = [
  // ---------------------------------------------------------------- TÍTULOS
  {
    id: 'titulo-atras', n: 1, cat: 'titulos', name: 'Título atrás da modelo',
    desc: '"BEYOND THE FRAME" gigante branco condensado com subida vertical lenta',
    apply: () => {
      addT({ text: 'BEYOND\nTHE FRAME', size: 150, y: 0.4, font: 'Bebas Neue', tracking: 0.06, animIn: 'rise', fadeIn: 1.1, fadeOut: 0.8, dur: 5 })
      return ['🔤 Título gigante adicionado (subida vertical lenta)']
    },
  },
  {
    id: 'subtitulo-duas-linhas', n: 2, cat: 'titulos', name: 'Subtítulo em duas linhas',
    desc: '"Where Attitude" / "Becomes Art." em serifa, cada linha com fade próprio',
    apply: () => {
      const t = st().playhead
      addT({ text: 'Where Attitude', y: 0.72, size: 44, font: 'Georgia', bold: false, italic: true, fadeIn: 0.7, dur: 5, start: t })
      useStore.setState((s2) => ({ tl: { ...s2.tl, text: s2.tl.text.map((c) => c) } }))
      addT({ text: 'Becomes Art.', y: 0.79, size: 44, font: 'Georgia', bold: false, italic: true, fadeIn: 0.7, dur: 4.6, start: t + 0.55 })
      return ['🔤 Duas linhas serifa com fades desfasados']
    },
  },
  {
    id: 'palavra-monumental', n: 3, cat: 'titulos', name: 'Palavra monumental',
    desc: '"ATTITUDE" enorme a atravessar o fundo com deriva lenta',
    apply: () => {
      addT({ text: 'ATTITUDE', size: 230, y: 0.38, tracking: 0.04, animIn: 'drift', fadeIn: 0.6, fadeOut: 0.6, dur: 6 })
      return ['🔤 Palavra monumental com deriva esquerda→direita']
    },
  },
  {
    id: 'entrada-letras', n: 4, cat: 'titulos', name: 'Entrada por letras',
    desc: '"BEYOND THE FRAME" letra a letra com tracking a expandir',
    apply: () => {
      addT({ text: 'BEYOND THE FRAME', size: 92, y: 0.44, animIn: 'letters', fadeIn: 1.6, fadeOut: 0.7, dur: 5.5, tracking: 0.05 })
      return ['🔤 Entrada letra a letra com tracking']
    },
  },
  {
    id: 'palavra-dividida', n: 5, cat: 'titulos', name: 'Palavra dividida',
    desc: '"BEYOND" abre ao meio, revela a modelo e volta a unir-se centrada',
    apply: () => {
      const t = st().playhead
      addT({ text: 'BE', x: 0.28, y: 0.44, size: 130, animIn: 'slide', fadeIn: 0.5, fadeOut: 0.4, dur: 2.2, start: t })
      addT({ text: 'YOND', x: 0.72, y: 0.44, size: 130, animIn: 'slide', fadeIn: 0.5, fadeOut: 0.4, dur: 2.2, start: t })
      addT({ text: 'BEYOND', x: 0.5, y: 0.44, size: 110, animIn: 'fade', fadeIn: 0.6, fadeOut: 0.6, dur: 3, start: t + 2.4 })
      return ['🔤 Meias-palavras a deslizar + título unido']
    },
  },
  {
    id: 'tres-palavras', n: 6, cat: 'titulos', name: 'Três palavras em sequência',
    desc: '"CONFIDENT." "MAGNETIC." "SOPHISTICATED." uma de cada vez',
    apply: () => {
      const t = st().playhead
      const palavras = ['CONFIDENT.', 'MAGNETIC.', 'SOPHISTICATED.']
      palavras.forEach((p, i) => addT({ text: p, y: 0.46, size: 78, animIn: 'pop', fadeIn: 0.35, fadeOut: 0.3, dur: 1.6, start: t + i * 1.7 }))
      return ['🔤 Três palavras em sequência no ritmo']
    },
  },
  {
    id: 'tipo-vertical', n: 7, cat: 'titulos', name: 'Tipo vertical',
    desc: '"MODERN FEMININITY" na lateral esquerda, a subir devagar',
    apply: () => {
      addT({ text: 'MODERN FEMININITY', vertical: true, x: 0.06, y: 0.5, size: 34, bold: false, animIn: 'rise', fadeIn: 1.4, fadeOut: 0.6, dur: 6, tracking: 0.1 })
      return ['🔤 Texto vertical na lateral com subida lenta']
    },
  },
  {
    id: 'titulo-linha', n: 8, cat: 'titulos', name: 'Título com linha',
    desc: '"STYLE IS PRESENCE" com régua azul gelo a desenhar-se por baixo',
    apply: () => {
      const t = st().playhead
      addT({ text: 'STYLE IS PRESENCE', y: 0.46, size: 72, tracking: 0.08, fadeIn: 0.6, dur: 5, start: t })
      addT({ text: '', graphic: 'line', y: 0.54, fadeIn: 1.2, fadeOut: 0.5, dur: 5, start: t + 0.3 })
      return ['🔤 Título + régua azul gelo desenhada']
    },
  },
  {
    id: 'frase-blocos', n: 9, cat: 'titulos', name: 'Frase em blocos',
    desc: '"CREATE YOUR OWN VISUAL IDENTITY" em três blocos com deslize preciso',
    apply: () => {
      const t = st().playhead
      const blocos: [string, number, number][] = [['CREATE', 0.4, 0.62], ['YOUR OWN', 0.5, 0.7], ['VISUAL IDENTITY', 0.6, 0.78]]
      blocos.forEach(([txt, x, y], i) => addT({ text: txt, x, y, size: 52, animIn: 'slide', fadeIn: 0.5, dur: 4.4, start: t + i * 0.6, tracking: 0.04 }))
      return ['🔤 Três blocos com deslizes horizontais']
    },
  },
  {
    id: 'titulo-espelhado', n: 10, cat: 'titulos', name: 'Título espelhado',
    desc: '"BEYOND THE FRAME" com reflexo subtil por baixo',
    apply: () => {
      addT({ text: 'BEYOND THE FRAME', size: 96, y: 0.42, flipY: true, tracking: 0.06, fadeIn: 0.7, fadeOut: 0.7, dur: 5 })
      return ['🔤 Título com reflexo espelhado']
    },
  },

  // ------------------------------------------------------------- TRANSIÇÕES
  { id: 'flash-azul', n: 11, cat: 'transicoes', name: 'Corte com flash azul', desc: 'Flash gelo muito curto entre planos', apply: () => setTrans('fadewhite', 0.18, 'flash claro curto') },
  { id: 'whip-pan', n: 12, cat: 'transicoes', name: 'Whip pan', desc: 'Desfoque horizontal rápido na direção da câmara', apply: () => setTrans('hblur', 0.25, 'whip pan (desfoque)') },
  { id: 'zoom-aproximacao', n: 13, cat: 'transicoes', name: 'Zoom de aproximação', desc: 'Push-in suave e regresso ao enquadramento', apply: () => [...setAnim('animIn', 'zoom'), ...setAnim('animDur', 1.2)] },
  { id: 'zoom-afastamento', n: 14, cat: 'transicoes', name: 'Zoom de afastamento', desc: 'Abre do close-up para a silhueta completa', apply: () => setAnim('animIn', 'zoom') },
  { id: 'match-cut', n: 15, cat: 'transicoes', name: 'Match cut gráfico', desc: 'Corte deslizante com linha gelo a acompanhar o gesto', apply: () => { const ch = setTrans('slideleft', 0.3, 'deslize'); addT({ text: '', graphic: 'line', y: 0.5, fadeIn: 0.25, fadeOut: 0.25, dur: 1 }); return [...ch, '📐 Linha gelo adicionada'] } },
  { id: 'iris-tipografica', n: 16, cat: 'transicoes', name: 'Íris tipográfica', desc: 'Abertura circular com "PRESENCE" letra a letra', apply: () => { const ch = setTrans('circleopen', 0.6, 'íris circular'); addT({ text: 'PRESENCE', y: 0.46, size: 70, tracking: 0.1, animIn: 'letters', fadeIn: 0.6, dur: 2, fadeOut: 0.4 }); return [...ch, '🔤 "PRESENCE" na abertura'] } },
  { id: 'desfoque-foco', n: 17, cat: 'transicoes', name: 'Desfoque para foco', desc: 'Começa fora de foco e assenta nítido', apply: () => setTrans('hblur', 0.4, 'desfoque → foco') },
  { id: 'corte-faixa', n: 18, cat: 'transicoes', name: 'Corte por faixa', desc: 'Faixa vertical gelo a varrer o frame', apply: () => setTrans('wipeleft', 0.3, 'faixa vertical') },
  { id: 'ritmo-tres-cortes', n: 19, cat: 'transicoes', name: 'Ritmo em três cortes', desc: 'Cortes rápidos no beat + plano final estável', apply: () => setTrans('fadefast', 0.12, 'corte no beat') },
  { id: 'rasto-movimento', n: 20, cat: 'transicoes', name: 'Rasto de movimento', desc: 'Eco de movimento de um frame durante a rotação', apply: () => setTrans('hblur', 0.12, 'eco de movimento') },

  // -------------------------------------------------------------- GRAFISMOS
  {
    id: 'moldura-fina', n: 21, cat: 'grafismos', name: 'Moldura fina',
    desc: 'Rectângulo branco fino com canto que abre e fecha na batida',
    apply: () => { addT({ text: '', graphic: 'frame', dur: 6, fadeIn: 0.4, fadeOut: 0.6 }); return ['📐 Moldura fina branca adicionada'] },
  },
  {
    id: 'mira-camera', n: 22, cat: 'grafismos', name: 'Mira de câmara',
    desc: 'Parênteses de foco editoriais (não cobrem o rosto)',
    apply: () => { addT({ text: '', graphic: 'brackets', x: 0.5, y: 0.38, dur: 2.5, fadeIn: 0.3, fadeOut: 0.4 }); return ['📐 Mira de câmara adicionada'] },
  },
  {
    id: 'linha-composicao', n: 23, cat: 'grafismos', name: 'Linha de composição',
    desc: 'Linha gelo fina que guia o olhar na composição',
    apply: () => { addT({ text: '', graphic: 'line', y: 0.56, dur: 3, fadeIn: 0.9, fadeOut: 0.5 }); return ['📐 Linha de composição adicionada'] },
  },
  {
    id: 'coordenadas', n: 24, cat: 'grafismos', name: 'Coordenadas de estúdio',
    desc: '"STUDIO 01 / BLUE ROOM / 09:16" num canto, discretas',
    apply: () => { addT({ text: 'STUDIO 01 / BLUE ROOM / 09:16', x: 0.2, y: 0.94, size: 26, bold: false, font: 'SF Pro Display', animIn: 'fade', fadeIn: 0.6, dur: 6, fadeOut: 0.6, tracking: 0.08 }); return ['📐 Coordenadas de estúdio no canto'] },
  },
  {
    id: 'numero-editorial', n: 25, cat: 'grafismos', name: 'Número de editorial',
    desc: '"01 / ATTITUDE" em layout de revista, fade lento',
    apply: () => { addT({ text: '01 / ATTITUDE', x: 0.78, y: 0.1, size: 32, bold: false, font: 'Georgia', italic: true, fadeIn: 1.0, fadeOut: 1.0, dur: 6, tracking: 0.1 }); return ['📐 Número de editorial no topo'] },
  },
  {
    id: 'tipografia-grelha', n: 26, cat: 'grafismos', name: 'Tipografia em grelha',
    desc: '"FORM / LIGHT / PRESENCE" em três colunas que colapsam numa linha',
    apply: () => {
      const t = st().playhead
      const cols: [string, number][] = [['FORM', 0.24], ['LIGHT', 0.5], ['PRESENCE', 0.76]]
      cols.forEach(([txt, x], i) => addT({ text: txt, x, y: 0.46, size: 46, animIn: 'rise', fadeIn: 0.5, dur: 2.8, start: t + i * 0.25, tracking: 0.06 }))
      addT({ text: 'FORM / LIGHT / PRESENCE', y: 0.46, size: 40, animIn: 'fade', fadeIn: 0.5, dur: 2.6, start: t + 3, tracking: 0.08 })
      return ['📐 Grelha de três colunas + linha única']
    },
  },
  {
    id: 'contorno-silhueta', n: 27, cat: 'grafismos', name: 'Contorno de silhueta',
    desc: 'Moldura gelo centrada que se dissolve de vez',
    apply: () => { addT({ text: '', graphic: 'brackets', x: 0.5, y: 0.5, dur: 2, fadeIn: 0.4, fadeOut: 0.8 }); return ['📐 Contorno editorial adicionado'] },
  },
  {
    id: 'grao-cine', n: 28, cat: 'grafismos', name: 'Grão cinematográfico',
    desc: 'Grão subtil + brilho gelo suave no clip selecionado',
    apply: () => {
      const v = selV()
      if (!v) return ['⚠️ Precisas de um clip de vídeo.']
      const f = { ...(v.filters || {}) }
      f.grain = 18
      st().patchClip('video', v.id, { filters: f, beauty: { ...(v.beauty || {}), glow: 12 } as never })
      return ['🎞️ Grão 18 + brilho gelo aplicados ao clip']
    },
  },
  {
    id: 'varredura-luz', n: 29, cat: 'grafismos', name: 'Varredura de luz',
    desc: 'Luz gelo a atravessar o fundo (subtil, sem tocar o rosto)',
    apply: () => {
      const v = selV()
      if (!v) return ['⚠️ Precisas de um clip de vídeo.']
      const f = { ...(v.filters || {}) }
      f.temperature = -25
      st().patchClip('video', v.id, { filters: f, beauty: { ...(v.beauty || {}), glow: 18 } as never })
      return ['💡 Varredura fria: temperatura −25 + brilho']
    },
  },
  {
    id: 'obturador', n: 30, cat: 'grafismos', name: 'Efeito de obturador',
    desc: 'Fecho circular refinado a introduzir o close-up',
    apply: () => setTrans('circleclose', 0.3, 'obturador circular') },

  // --------------------------------------------------------------- DETALHES
  {
    id: 'destaque-oculos', n: 31, cat: 'detalhes', name: 'Destaque dos óculos',
    desc: 'Linha de chamada + "A PLAYFUL SENSE OF MYSTERY"',
    apply: () => {
      const t = st().playhead
      addT({ text: '', graphic: 'brackets', x: 0.5, y: 0.36, dur: 3, fadeIn: 0.3, fadeOut: 0.4, start: t })
      addT({ text: 'A PLAYFUL SENSE OF MYSTERY', x: 0.5, y: 0.24, size: 30, bold: false, font: 'Georgia', italic: true, fadeIn: 0.5, dur: 3, start: t + 0.3, tracking: 0.06 })
      return ['💎 Óculos destacados com legenda editorial']
    },
  },
  {
    id: 'destaque-mala', n: 32, cat: 'detalhes', name: 'Destaque da mala',
    desc: 'Moldura limpa + "ARCHITECTURAL ELEGANCE"',
    apply: () => {
      const t = st().playhead
      addT({ text: '', graphic: 'brackets', x: 0.5, y: 0.62, dur: 3, fadeIn: 0.3, fadeOut: 0.4, start: t })
      addT({ text: 'ARCHITECTURAL ELEGANCE', x: 0.5, y: 0.78, size: 30, bold: false, font: 'Georgia', italic: true, fadeIn: 0.5, dur: 3, start: t + 0.3, tracking: 0.06 })
      return ['💎 Mala destacada com legenda']
    },
  },
  { id: 'detalhe-textura', n: 33, cat: 'detalhes', name: 'Detalhe de textura', desc: 'Push-in macro ao tecido e regresso', apply: () => [...setAnim('animIn', 'zoom'), ...setAnim('animDur', 0.9)] },
  {
    id: 'pormenor-circulo', n: 34, cat: 'detalhes', name: 'Pormenor em círculo',
    desc: 'Círculo de detalhe ligado ao acessório (na preview)',
    apply: () => { addT({ text: '', graphic: 'circle', x: 0.78, y: 0.26, dur: 2.5, fadeIn: 0.3, fadeOut: 0.4 }); return ['💎 Círculo de pormenor adicionado (preview)'] },
  },
  {
    id: 'etiqueta-editorial', n: 35, cat: 'detalhes', name: 'Etiqueta editorial',
    desc: '"BLACK / FORM / ATTITUDE" ao lado da modelo',
    apply: () => { addT({ text: 'BLACK / FORM / ATTITUDE', x: 0.84, y: 0.42, size: 28, bold: false, font: 'SF Pro Display', vertical: false, tracking: 0.12, fadeIn: 0.5, dur: 4, fadeOut: 0.5 }); return ['💎 Etiqueta editorial lateral'] },
  },
  {
    id: 'oculos-brilho', n: 36, cat: 'detalhes', name: 'Óculos com brilho',
    desc: 'Virogela de luz subtil quando a modelo roda',
    apply: () => { addT({ text: '✦', x: 0.56, y: 0.34, size: 44, animIn: 'pop', fadeIn: 0.2, fadeOut: 0.3, dur: 1 }); return ['💎 Glint de luz adicionado'] },
  },
  {
    id: 'silhueta-arq', n: 37, cat: 'detalhes', name: 'Silhueta arquitetónica',
    desc: 'Contorno geométrico a ecoar a mala por um segundo',
    apply: () => { addT({ text: '', graphic: 'brackets', x: 0.5, y: 0.62, dur: 1.2, fadeIn: 0.2, fadeOut: 0.6 }); return ['💎 Contorno arquitetónico breve'] },
  },
  {
    id: 'contraste-preto-azul', n: 38, cat: 'detalhes', name: 'Contraste preto e azul',
    desc: '"BLACK IS AN ATTITUDE" em branco sobre o fundo azul',
    apply: () => { addT({ text: 'BLACK IS AN ATTITUDE', y: 0.82, size: 62, tracking: 0.08, fadeIn: 0.6, dur: 3.5, fadeOut: 0.6 }); return ['💎 Frase de contraste adicionada'] },
  },
  {
    id: 'icones-minimalistas', n: 39, cat: 'detalhes', name: 'Ícones minimalistas',
    desc: 'Três marcadores finos na zona segura inferior',
    apply: () => { addT({ text: '◦   ◦   ◦', y: 0.92, size: 34, bold: false, tracking: 0.2, fadeIn: 0.4, fadeOut: 0.5, dur: 3 }); return ['💎 Marcadores minimalistas inferiores'] },
  },
  {
    id: 'sequencia-detalhes', n: 40, cat: 'detalhes', name: 'Sequência de detalhes',
    desc: 'Marcadores "01 / 02 / 03" que atualizam com cada plano',
    apply: () => {
      const t = st().playhead
      ;['01', '02', '03'].forEach((num, i) => addT({ text: `${num} / 03`, x: 0.86, y: 0.9, size: 30, font: 'Bebas Neue', animIn: 'fade', fadeIn: 0.15, fadeOut: 0.15, dur: 1.2, start: t + i * 1.3 }))
      return ['💎 Marcadores numerados sequenciais']
    },
  },

  // --------------------------------------------------------- RITMO E FINAL
  {
    id: 'legenda-grande', n: 41, cat: 'final', name: 'Legenda grande ao fundo',
    desc: '"EVERY GESTURE HAS INTENTION" revelada palavra a palavra',
    apply: () => { addT({ text: 'EVERY GESTURE HAS INTENTION', y: 0.46, size: 80, animIn: 'typewriter', fadeIn: 2.2, fadeOut: 0.7, dur: 6, tracking: 0.05 }); return ['🎬 Legenda grande com revelação progressiva'] },
  },
  {
    id: 'ecra-dividido', n: 42, cat: 'final', name: 'Frase em ecrã dividido',
    desc: 'Divisão vertical com "CLASSIC / CONTEMPORARY" entre painéis',
    apply: () => { const ch = setTrans('wipeleft', 0.5, 'divisão vertical'); addT({ text: 'CLASSIC / CONTEMPORARY', y: 0.5, size: 44, bold: false, font: 'Georgia', italic: true, fadeIn: 0.5, dur: 4, fadeOut: 0.5, tracking: 0.06 }); return [...ch, '🎬 Frase central adicionada'] },
  },
  {
    id: 'pausa-dramatica', n: 43, cat: 'final', name: 'Pausa dramática',
    desc: 'Pausa no olhar + "ELEGANCE IS PRESENCE" em fade lento',
    apply: () => { addT({ text: 'ELEGANCE IS PRESENCE', y: 0.46, size: 58, bold: false, italic: true, font: 'Georgia', fadeIn: 1.3, fadeOut: 0.9, dur: 5.5, tracking: 0.1 }); return ['🎬 Pausa dramática com frase serifa'] },
  },
  {
    id: 'tipo-movimento', n: 44, cat: 'final', name: 'Tipografia que acompanha movimento',
    desc: '"CREATE YOUR OWN RULES" segue o movimento e assenta',
    apply: () => { addT({ text: 'CREATE YOUR OWN RULES', y: 0.78, size: 54, animIn: 'slide', fadeIn: 0.8, fadeOut: 0.6, dur: 4.5, tracking: 0.06 }); return ['🎬 Frase com deslize de acompanhamento'] },
  },
  {
    id: 'repeticao-ritmica', n: 45, cat: 'final', name: 'Repetição rítmica',
    desc: '"MOVE" três vezes com tamanho e opacidade a diminuir',
    apply: () => {
      const t = st().playhead
      ;[[120, 1], [86, 0.75], [58, 0.55]].forEach(([sz, _o], i) => {
        const c = addT({ text: 'MOVE', y: 0.4 + i * 0.08, size: sz as number, animIn: 'pop', fadeIn: 0.15, fadeOut: 0.25, dur: 1.1, start: t + i * 0.7 })
        void c
      })
      return ['🎬 Três "MOVE" no ritmo, a desvanecer']
    },
  },
  { id: 'eco-pose', n: 46, cat: 'final', name: 'Eco de pose', desc: 'Ecos translúcidos da pose anterior, removidos com suavidade', apply: () => setTrans('hblur', 0.15, 'eco de pose') },
  {
    id: 'contagem-final', n: 47, cat: 'final', name: 'Contagem final',
    desc: '"01—02—03" rápida antes do plano herói final',
    apply: () => {
      const t = st().playhead
      ;['01', '02', '03'].forEach((num, i) => addT({ text: num, y: 0.48, size: 96, animIn: 'pop', fadeIn: 0.1, fadeOut: 0.2, dur: 0.6, start: t + i * 0.5 }))
      return ['🎬 Contagem 01—02—03 antes do herói']
    },
  },
  {
    id: 'frase-encerramento', n: 48, cat: 'final', name: 'Frase de encerramento',
    desc: '"TRUE STYLE COMMANDS ATTENTION" + fundir a preto no fim',
    apply: () => {
      const ch = setTrans('fadeblack', 0.8, 'fusão a preto')
      addT({ text: 'TRUE STYLE COMMANDS ATTENTION', y: 0.46, size: 62, fadeIn: 0.9, fadeOut: 1.2, dur: 5, tracking: 0.07 })
      return [...ch, '🎬 Frase de encerramento adicionada']
    },
  },
  {
    id: 'cartao-final', n: 49, cat: 'final', name: 'Cartão de título final',
    desc: 'Cartão azul gelo com "BEYOND THE FRAME" + subtítulo',
    apply: () => {
      const t = st().playhead
      addT({ text: 'BEYOND THE FRAME', y: 0.44, size: 104, tracking: 0.08, fadeIn: 1.2, fadeOut: 0.8, dur: 6, start: t })
      addT({ text: 'Where Attitude Becomes Art.', y: 0.56, size: 36, bold: false, italic: true, font: 'Georgia', fadeIn: 1.4, fadeOut: 0.8, dur: 6, start: t + 0.6 })
      return ['🎬 Cartão de título final adicionado']
    },
  },
  {
    id: 'final-assinatura', n: 50, cat: 'final', name: 'Final com assinatura',
    desc: 'Título atrás da modelo, avanço no fade e ecrã azul-preto',
    apply: () => {
      const ch = setTrans('fadeblack', 1.0, 'final azul-preto')
      addT({ text: 'BEYOND THE FRAME', size: 130, y: 0.42, tracking: 0.06, animIn: 'rise', fadeIn: 1.4, fadeOut: 1.4, dur: 6 })
      return [...ch, '🎬 Assinatura final com subida lenta']
    },
  },
]
