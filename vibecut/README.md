# ✂ VibeCut AI — Editor de Vídeo Profissional

![VibeCut AI — Editor de vídeo profissional](assets/banner.png)

**Aspeto do editor (logo, preview, timeline e inspetor):**

![VibeCut AI — aspeto do editor](SCREENSHOT.png)

Editor de vídeo completo que corre **no teu computador** (Mac, Windows ou Linux)
e também **no telemóvel** (Android/iPhone via navegador, no mesmo Wi-Fi).

- Interface web moderna (React + TypeScript), tema escuro
- Renderização final profissional com **FFmpeg** (MP4 H.264 + AAC)
- **Os ficheiros originais nunca são alterados** — tudo é não-destrutivo

---

## 🚀 Instalação (Windows)

### Atalho de um clique (novo)

1. Descarrega a pasta do projeto (botão verde **Code → Download ZIP** no GitHub) e extrai
2. **Windows:** faz duplo clique em `start-windows.bat` — instala as dependências, avisa se falta o FFmpeg e abre o editor no navegador
3. **Mac/Linux:** num terminal, `./start-mac-linux.sh`
4. Para instalar como aplicação (janela própria + funciona offline na interface), clica **⤓ Instalar app** na barra superior do editor


1. Instala **Python 3.11+** — https://www.python.org/downloads/
   (no instalador, marca ✅ "Add Python to PATH")
2. Instala **Node.js 18+** (só se quiseres modificar o frontend — a app já vem compilada) — https://nodejs.org
3. Instala **FFmpeg**:
   - Windows: descarrega de https://www.gyan.dev/ffmpeg/builds/ (build "full") e
     extrai; adiciona a pasta `bin` ao PATH
   - Mac: `brew install ffmpeg`  ·  Linux: `sudo apt install ffmpeg`
4. Num terminal, dentro da pasta `vibecut/backend`:

```bash
pip install -r requirements.txt
python run.py
```

5. O navegador abre em **http://localhost:8557** — pronto a usar! 🎉

## 📱 Usar no telemóvel (Android / iPhone)

1. O computador e o telemóvel têm de estar na **mesma rede Wi-Fi**
2. No computador descobre o IP (Windows: `ipconfig` → IPv4; Mac: `ifconfig | grep inet`)
3. No navegador do telemóvel abre: `http://IP-DO-PC:8557` (ex.: `http://192.168.1.50:8557`)
4. A interface adapta-se ao ecrã: pré-visualização em cima, linha do tempo em baixo,
   botões de toque grandes.

## 🧪 Testes (Fase 1)

O motor de render tem testes automatizados (pytest):

```bash
cd backend
pip install -r requirements.txt pytest httpx
python -m pytest tests -v
```

100+ testes cobrem: atempo, escape de drawtext, layout da linha do tempo
(inícios com transições), timeline do frontend sem `start` (bug corrigido),
vídeo sem faixa de áudio (bug corrigido), `/api/health` (bug corrigido),
texto multilinha e upload real com ffprobe, e a **Agent API** (`tests/test_agent.py`,
`tests/test_agent_api.py`): projetos, clipe, undo/redo, preview
determinística, validações e verificação de exportação.

## ✅ Correções da Fase 1 (auditoria + estabilização)

1. **Exportação pela interface falhava com 2+ clipes** — o backend dependia de
   um `start` que o frontend nunca enviava (`KeyError`). Agora o backend calcula
   sempre os inícios pela ordem dos clipes (`video_layout_starts`, igual à preview).
2. **Vídeo sem faixa de áudio quebrava o render** — o `hasAudio` real do ffprobe
   é agora respeitado (não gera `[N:a]` inexistente).
3. **`/api/health` dava 404** — rota movida para antes do mount `/`.
4. **Preview ≠ Export** — `gamma` dos presets Cinema/Teal (ignorado nos dois lados) removido.
5. **Preview sem som** — os vídeos tocam no preview com o volume/mute do clipe.
6. Tipos `VClip` completos (`filters`, `animIn`, `animOut`, `animDur`).

## ✨ O que já funciona (MVP + extras)

| Área | Funcionalidades |
|---|---|
| **Mídia** | Importar vídeos/fotos/áudio (arrastar ou toque), miniaturas, biblioteca com filtros |
| **Linha do tempo** | Trilhas de vídeo, áudio e texto · arrastar, cortar bordas, dividir (✂), duplicar, apagar |
| **Velocidade** | 0.25× a 4× (vídeo e áudio) |
| **Volume** | Volume por clip, silenciar, fades de áudio |
| **🎞 Filtros de cinema** | Cinema, Teal & Orange, Vintage, P&B, Noir, Vívido, Frio, Quente, Desbotado + brilho/contraste/saturação/matiz manuais |
| **💄 Moda & beleza** | Soft Glam, Beleza (pele suave), Editorial Moda, Golden Hour, Bronze Glow, Rosé — tons de pele preservados |
| **🌀 Animações (motion graphics)** | Entrada/saída de vídeo: fade, zoom, deslizar (4 direções) · texto: fade, deslizar, pop |
| **⇋ Transições** | **57 tipos** (todas as transições xfade do FFmpeg): fades (suave/preto/branco/rápido/lento/cinza), cortinas (8), empurrar/cobrir/revelar (12), círculo, recortes, radial, zoom, suaves (4), abrir/fechar horizontal e vertical, diagonais (4), fatias (4), comprimir, pixelizar, desfoque, distância, vento (4) |
| **✨ Retoque de pele** | Suavização real numa zona oval posicionável (X/Y/tamanho) com borda suave — `maskedmerge` no export e preview WYSIWYG; olhos, boca e cabelo fora do oval ficam nítidos |
| **🅣 Texto/legendas** | Fontes (Montserrat incluída + do sistema), cores, fundo, estilos rápidos (Cinema, Pop, Barra, Elegante, Destaque), posição livre |
| **Proporções** | 16:9 (YouTube), 9:16 (Reels/TikTok), 1:1, 4:5 (Instagram) |
| **Exportar** | MP4 H.264 até **8K** (720p, 1080p HD, 1440p, 1800p, 4K, 8K), qualidade alta/média/leve, com **barra de progresso**, áudio normalizado a -14 LUFS |
| **💾 Projetos** | Guardar/abrir em JSON, autosave contínuo, desfazer/refazer (Ctrl+Z / Ctrl+Y) · **Novo projeto** com isolamento de mídia (cada projeto só mostra a sua mídia) |
| **✨ Assistente IA** | Ligar ao **Claude, ChatGPT, Groq, OpenRouter, Gemini** para ideias, roteiros, legendas, traduções — e usar a resposta como texto no vídeo |
| **🧠 Editor IA (Fase 5)** | Editar a timeline por **comandos em linguagem natural**: remover silêncios, legendas automáticas com estilo, traduzir legendas, transições, filtros, música, velocidade, cortar a N segundos, remover ruído — motor local offline + LLM opcional; nunca destrói o original (com undo) |
| **🎤 Legendas automáticas** | Transcrição **whisper** (PT/NL/EN, word timestamps), estilos **Bonito / TikTok / Cinema**, fontes **Poppins ExtraBold** e **Bebas Neue** incluídas |
| **🌐 Tradução** | Tradução offline das legendas com Argos Translate (rota automática via inglês para línguas sem par direto) |
| **🎨 Cor pro** | Curvas (Curva S, Fade, Contraste, Sombras), sliders de sombras/meios/realces, temperatura, tinte, **balanço de brancos automático** (gray-world), remoção de ruído de vídeo e áudio |
| **◀◀ Reverso** | Reproduzir qualquer clip **para a frente ou para trás** (export real com `reverse`/`areverse`) |
| **💥 Efeitos sonoros** | Biblioteca de **112 SFX originais** em 12 categorias (Câmara, Tecnologia, Passos e corpo, Veículos, Natureza, Fogo, Impactos, Transições, UI e pop, Ritmo, Multidão, Geral) com busca, filtro por categoria, preview e “+ timeline”; adiciona os teus mp3/wav. Todos os sons são **sintetizados localmente** (sem assets de terceiros) — regeneráveis com `python tools/gen_sfx.py` |
| **🪄 Templates Inteligentes** | «Pequenos realizadores»: **🛍️ Product Cinema AI** (anúncio: gancho→produto→CTA + copy IA), **🏠 Property Film AI** (percurso com divisões + multi-formato), **🧳 StoryTrip AI** (cronologia por EXIF, história em 3 atos) — montam a timeline completa com um clique |
| **✦ Templates Editoriais 9:16** | **50 motion graphics de moda** (títulos atrás da modelo, palavra monumental, tipo vertical, reflexo, whip pan, íris tipográfica, moldura fina, mira, coordenadas, contagem final, cartão de título…) em 5 categorias, com botão próprio no cabeçalho e na barra de telemóvel; aplicam-se no cursor com undo, texto branco/preto/azul gelo, e funcionam em telemóvel, tablet, Mac e Windows |
| **🎥 Estabilização** | Remove tremores da câmara com **vidstab 2-passes** (FFmpeg): análise uma vez por asset, força **baixa/média/alta**, bordas escondidas com zoom automático + nitidez compensada |
| **🖼 Fotos no export** | Imagens renderizadas com ken burns (zoom) no export real (`-loop 1`) — antes só na preview |

### Atalhos de teclado
`Espaço` reproduzir/pausar · `S` dividir · `D` duplicar · `Del` apagar · `←/→` mover frame (`Shift` = 1s) · `Ctrl+Z/Y` desfazer/refazer

## 🎙 Narração com vozes de personagens (PT-PT)

Botão **🗣 Vozes** na barra superior: 6 personagens com foto (avatar), cada uma
com voz própria de **português de Portugal** — João (homem adulto), Ana (mulher
adulta), Miguel (homem jovem), Sofia (mulher jovem), Tomás (menino) e Beatriz
(menina). Escreve o texto, escolhe a personagem e clica **Gerar narração**: o
áudio entra direto na trilha A1. Podes também **traduzir o texto** antes de
narrar (inglês, espanhol, francês, alemão, italiano, neerlandês — tradução
offline via Argos). A síntese usa voz neural (edge-tts) e precisa de internet;
sem rede aparece uma mensagem clara.

## ✨ Beleza (appearance) — fases 1 e 2

Coluna de ferramentas **à esquerda da timeline**, cada uma com a sua miniatura
ilustrativa (SVG original): **Retoque** (suavização de pele com máscara YCbCr
que preserva olhos e boca), **Brilho** (glow nos realces), **Nitidez**,
**Luminosidade**, **Contraste**, **Calor** — e, na fase 2, ferramentas de
**Rosto**: Fino, Mandíbula, Olhos, Nariz, Boca + **Maquilhagem**: Tinte lábios,
Blush e Sombra.

**Fase 2 — face tracking local (MediaPipe, offline)**: deteção de até 3 rostos
no telemóvel/desktop (modelo + WASM servidos localmente, sem CDN), marcos
suavizados com filtro One Euro (sem tremores), máscara oval por rosto com
feather (a pele só suaviza dentro do rosto) e remodelação natural limitada a
±8%. Sem rosto detetado, os efeitos de rosto saltam sem cintilação.

Toca numa ferramenta para aplicar um valor sugerido e abre o painel com
sliders 0–100 + botão **👁 Antes/Depois** (manter premido para comparar). Tudo
não destrutivo: guardado no clip, suportado por undo/redo. Os parâmetros da
fase 1 têm render idêntico na exportação (FFmpeg); os de rosto/maquilhagem da
fase 2 são preview (export frame-a-frame na fase 4). Preview com passe WebGL;
sem WebGL, fallback 2D automático.

## 🎞 Cor e imagem pro

No inspetor, com um clip de vídeo selecionado:

- **Nitidez** (unsharp) e **grão de filme** — sliders 0–100 com pré-visualização
  em tempo real e render idêntico no FFmpeg
- **Balanço de brancos**: temperatura (quente ↔ frio), tinte (verde ↔ magenta) e
  balanço automático gray-world
- **LOG → Rec.709**: opção "🎞 LOG → Rec.709 (cor real)" nas curvas — recupera
  pretos e contraste de filmagens gravadas em log
- Curvas manuais (sombras/meios/realces) e presets de cor (cinema, teal &
  orange, golden hour…)

## 🤖 API de edição local para IA (Agent API)

Para além do Assistente IA dentro do editor, existe uma **API REST local
documentada** (`/api/agent`) que permite a um assistente de IA ou script
inspecionar e editar o projeto de forma fiável: ler o estado estruturado
(IDs estáveis, trilhas, in/out, transições, texto, áudio), criar/abrir/
duplicar projetos, importar mídia, adicionar/mover/cortar/dividir/apagar
clips, definir proporção/fps/resolução/duração, undo/redo,
pré-visualização determinística e exportação **com verificação**
(o backend abre e descodifica o MP4 resultante). Para automação há ainda:
**lote atómico de operações** (`POST /ops` — tudo ou nada, um `undo` desfaz
o lote), **legendas estilizadas** com presets (`POST /subtitles`), **comando
em linguagem natural** com motor local offline (`POST /command`), **manifesto
de capacidades** (`GET /capabilities`), **polling barato** (`GET /state?since=N`),
contador de **revisão** em todas as respostas de estado, **títulos animados**
(`POST /titles`), catálogo de estilos (`GET /presets`), **trilha de sobreposição
V2** com PiP e **chroma key** (green screen), **ducking automático**
(`POST /ducking` — a música baixa quando há fala) e **legendas SRT/VTT**
(`GET /subtitles/srt`, `GET /subtitles/vtt`, `POST /subtitles/import`),
**narração TTS com 6 vozes PT-PT** (`POST /api/voices/narrate` + ação
`narration` em `/ops`), **nitidez/grão/LOG** como filtros de clip.

**Tipografia Apple + Liquid Glass**: presets de legendas `apple`, `liquid-glass`,
`apple-rounded` e `apple-serif` (fontes SF Pro Display/Rounded e New York) com
vidro fosco (brilho, contorno e cantos arredondados na preview; caixa
translúcida na exportação), **animação "máquina de escrever"** estilo CapCut e
títulos animados estilo Apple/Final Cut. Na timeline: botões **🅰 Título** e
**🫧 Liquid Glass**, painel de informação do clip selecionado (início, duração,
src in/out, streams V/A, fonte e animações) e cabeças de trilha com papéis
coloridos estilo Final Cut (vídeo/áudio/texto/sobreposição) e botões **⬇ SRT**
(exportar legendas) e **⬆ SRT** (importar ficheiro SRT/VTT). No inspetor:
ducking automático nos clips de áudio, painel de sobreposição (posição,
escala, chroma key).

Documentação completa: [docs/AGENT-API.md](docs/AGENT-API.md)

As chaves de IA ficam **só no backend** (`backend/.env`) — nunca no
frontend nem no browser.

## 📴 Funcionamento offline (PWA — instalar no computador)

O VibeCut é uma **PWA instalável**: depois de abrir o editor uma vez, podes
instalá-lo como aplicação e a interface (menus, timeline, inspetor)
funciona **offline**. A renderização final e a análise de IA são feitas pelo
backend local (FFmpeg + Whisper + Argos), que já corre sem internet — só as
chamadas a provedores de LLM opcionais precisam de rede.

**Instalar no desktop (Chrome/Edge):** abre `http://localhost:8557` → botão
**⤓ Instalar app** na barra superior (ou ícone de instalação na barra de
endereço) → o VibeCut ganha ícone próprio e abre em janela própria.

**Instalar no telemóvel:** abre `http://IP-DO-PC:8557` no Chrome → menu ⋮ →
"Adicionar ao ecrã principal" (iPhone/Safari: Partilhar → "Para o ecrã principal").

**Nota honesta:** a página guarda em cache os assets do editor (service
worker `sw.js`), mas os ficheiros de mídia importados continuam a vir do
backend local — se o servidor não estiver a correr, podes ver a interface
offline mas não as mídias nem exportar.

## 🤖 Configurar as chaves de IA (opcional)

Copia `backend/.env.example` para `backend/.env` e cola a tua chave:

```
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...
```

As chaves ficam só no teu computador. Sem chaves, tudo o resto funciona offline.

## 🗺 Roadmap (próximos passos)

1. ✅ MVP — import, timeline, trim/split, texto, velocidade, filtros, animações, transições, export MP4
2. ⏳ Estabilização (FFmpeg vidstab) com força baixa/média/alta
3. ⏳ LUTs `.cube` importáveis + presets avançados
4. ⏳ Legendas automáticas (faster-whisper: PT-PT, NL, EN) + tradução IA + export .srt
5. ⏳ Biblioteca de efeitos sonoros (pasta `sfx/`) + ducking automático
6. ⏳ Suavização de pele (MediaPipe) natural
7. ⏳ Proxy low-res para pré-visualização fluida de 4K

## ❗ Resolução de problemas

- **"ffmpeg não encontrado"** — instala o FFmpeg e reinicia o terminal (passo 3)
- **O telemóvel não abre** — confirma o mesmo Wi-Fi e o IP correto; firewall do PC pode estar a bloquear a porta 8557
- **Fonte não aparece na exportação** — copia o `.ttf` da fonte para `backend/fonts/` (a Montserrat já lá está)
- **Render lento em 4K** — exporta primeiro em 1080p para testar; 4K é pesado em qualquer computador

## 📁 Estrutura

```
vibecut/
├─ backend/          # FastAPI + FFmpeg (corre com python run.py)
│  ├─ app/           # API + motor de render
│  ├─ fonts/         # Montserrat (para texto/legendas exportadas)
│  ├─ media/         # os teus ficheiros importados (originais intactos)
│  ├─ renders/       # MP4 exportados
│  └─ projects/      # projetos JSON + autosave
└─ frontend/         # React + TypeScript (dist/ já compilada)
```
