# 🤖 VibeCut Agent API — edição local para assistentes de IA

API REST local (mesma porta do editor, `http://localhost:8557`) que permite a um
assistente de IA ou script de automação **inspecionar e editar** um projeto
VibeCut de forma fiável — não só dar conselhos, mas ler o estado real,
modificar a linha do tempo e verificar exportações.

- Base URL: `http://localhost:8557/api/agent`
- Formato: JSON (importação de mídia usa `multipart/form-data`)
- **Nunca altera os ficheiros originais** — tudo não-destrutivo
- Toda a edição é **validada e reversível** (histórico undo/redo por projeto)
- Operações destrutivas (sobrescrever/apagar projetos) exigem confirmação explícita

## Arrancar

```bash
cd vibecut/backend
pip install -r requirements.txt
python run.py          # abre http://localhost:8557
```

A API responde em `http://localhost:8557/api/agent/...` (mesmo servidor que
serve o editor — não precisa de portas extra).

## Conceitos

- **Projeto ativo**: vive em memória; `project/new` ou `project/open` definem
  qual. `project/save` grava em `backend/projects/{nome}.json`.
- **Histórico**: cada operação de edição valida primeiro (erro → nada muda) e
  depois guarda um snapshot; `undo`/`redo` restauram (máx. 60 passos).
- **Isolamento de mídia**: cada projeto tem a sua lista `assetIds`. Mídia de
  outros projetos **não aparece** num projeto novo — só entra com importação
  explícita (`media/import`) ou ao adicionar um clip com `assetId`.
- **Trilhas**: `video` (sequencial, transições entre clips), `audio` e `text`
  (posicionamento livre em segundos).
- **IDs estáveis**: clips e mídia têm ids estáveis (ex.: `a1b2c3d4e5`) que não
  mudam entre operações — usa-os para manipular clips.
- **Chaves de IA**: ficam só em `backend/.env` (nunca no browser). Ver
  `.env.example`; `GET /api/ai/status` mostra os fornecedores com chave.

## Estado e projetos

| Método | Rota | Descrição |
|---|---|---|
| GET | `/state` | Estado estruturado completo do projeto ativo |
| GET | `/state?since=N` | Polling: se a revisão ainda é `N`, devolve só `{"changed": false, "revision": N}` |
| GET | `/capabilities` | Manifesto máquina-legível (ações, presets, transições, filtros, limites) |
| POST | `/project/new` | Criar projeto (`{name, aspect?, fps?, overwrite?}`) |
| POST | `/project/open` | Abrir projeto de disco (`{name}`) |
| POST | `/project/save` | Guardar projeto ativo em disco |
| POST | `/project/duplicate` | Duplicar (`{fromName, toName, overwrite?}`) |
| GET | `/project/list` | Lista de projetos guardados |
| DELETE | `/project/{name}?confirm=true` | Apagar (exige `confirm=true`) |

### GET /state (contrato)

```json
{
  "schema": "vibecut-agent/1",
  "project": {"name": "demo", "aspect": "16:9", "fps": 30,
              "resolution": "1080", "outputSize": [1920, 1080], "duration": 9.5},
  "tracks": [
    {"name": "video", "clips": [{
        "id": "ab12cd34ef", "track": "video", "index": 0,
        "assetId": "1a2b3c4d5e6f", "filename": "a1_clip.mp4",
        "srcIn": 0, "srcOut": 4, "start": 0, "dur": 4, "speed": 1,
        "audio": {"volume": 1, "muted": false, "fadeIn": 0, "fadeOut": 0},
        "transition": {"type": "fade", "dur": 0.5},
        "filters": {}, "animIn": null, "animOut": null, "animDur": null,
        "reverse": false, "hasVideo": true, "hasAudio": true}]},
    {"name": "audio", "clips": []},
    {"name": "text",  "clips": [{
        "id": "ff65ee43dd", "track": "text", "start": 0.5, "dur": 3,
        "text": "Título", "position": {"x": 0.5, "y": 0.8},
        "style": {"size": 56, "color": "#ffffff", "bg": false, "bgColor": "#000000",
                  "bgAlpha": 0.45, "bold": true, "italic": false, "font": "Montserrat"},
        "fades": {"fadeIn": 0.3, "fadeOut": 0.3}, "animIn": "fade", "animOut": "fade"}]}
  ],
  "assets": [{"id": "1a2b3c4d5e6f", "filename": "a1_clip.mp4", "name": "clip.mp4",
              "type": "video", "duration": 10, "width": 1280, "height": 720,
              "hasVideo": true, "hasAudio": true, "url": "/media/files/a1_clip.mp4",
              "inProject": true, "fileExists": true}],
  "history": {"undo": 3, "redo": 0},
  "revision": 4,
  "changed": true,
  "exports": []
}
```

- `start` dos clips de vídeo é calculado pelo backend (transições incluídas) —
  nunca confies num `start` enviado pelo cliente.
- `srcIn`/`srcOut` são segundos **no ficheiro de origem**; `dur` é a duração na
  timeline (`srcOut − srcIn = dur × speed`).
- `exports` inclui as últimas exportações deste servidor com estado/verificação.

## Mídia

| Método | Rota | Descrição |
|---|---|---|
| POST | `/media/import` | Importar ficheiro (multipart `file`) para o projeto ativo |
| GET | `/media` | Média do projeto ativo (isolada por projeto) com `fileExists`/`status` |
| GET | `/media/{id}` | Estado da mídia (existe, tipo, duração, `inProject`) |

A importação devolve o asset completo com `hasVideo`/`hasAudio` reais
(ffprobe) — o mesmo contrato que `GET /state` usa em `assets`.

## Clipes

| Método | Rota | Corpo |
|---|---|---|
| POST | `/clip/add` | `{kind: "video"\|"audio"\|"text", assetId?, text?, index?, start?, dur?, srcIn?, x?, y?, size?, color?, font?}` |
| POST | `/clip/remove` | `{id}` |
| POST | `/clip/move` | vídeo: `{id, index}` · áudio/texto: `{id, start}` |
| POST | `/clip/trim` | `{id, srcIn?, srcOut?, dur?, start?}` (video/áudio) |
| POST | `/clip/split` | `{id, at}` — `at` = segundos **dentro do clip** |
| POST | `/clip/duplicate` | `{id}` |
| POST | `/clip/update` | `{id, patch}` — campos permitidos por tipo (abaixo) |
| POST | `/clip/transition` | `{id, type, dur}` — 57 transições xfade do FFmpeg |

Campos permitidos em `patch`:

- **video**: `speed` (0.25–4), `volume`, `muted`, `fadeIn`, `fadeOut`,
  `fit` (`cover`\|`contain`), `transition` `{type, dur}`, `filters` (ex.:
  `{"curve":"curvaS","contrast":1.1,"temperature":20}`), `animIn`/`animOut`
  (`none,fade,zoom,slide-left,right,up,down`), `animDur`, `retouch`, `reverse`
- **audio**: `start`, `dur`, `srcIn`, `speed`, `volume`, `fadeIn`, `fadeOut`
- **text**: `text`, `start`, `dur`, `x`/`y` (0–1), `size`, `color`, `bg`,
  `bgColor`, `bgAlpha`, `bold`, `italic`, `font`, `fadeIn`, `fadeOut`,
  `animIn`/`animOut` (`none,fade,slide,pop`)

Campos fora da lista devolvem **400** com a lista de permitidos.

## Definições do projeto

| Método | Rota | Corpo |
|---|---|---|
| POST | `/settings` | `{aspect?: "16:9"\|"9:16"\|"1:1"\|"4:5", fps?: 1–240, resolution?: "720"\|"1080"\|"1440"\|"1800"\|"2160"\|"4320"}` |
| POST | `/duration` | `{seconds}` — encurta (trunca do fim) ou estende o último clip de vídeo |

A duração da timeline deriva sempre dos clips; `/duration` ajusta os clips
para atingir o alvo (respeitando a duração dos assets).

## Histórico

| Método | Rota | Descrição |
|---|---|---|
| POST | `/undo` | Desfazer a última operação (409 se não houver) |
| POST | `/redo` | Refazer (409 se não houver) |

## Pré-visualização (determinística)

`GET /preview` devolve o estado calculado **a partir do projeto** (sem estado
de UI): `{aspect, size, fps, duration, frames, clips:[{id, kind, start, dur,
assetId, url, hasVideo, hasAudio, mediaReady, error}]}`. Duas chamadas seguidas
devolvem sempre o mesmo resultado. `mediaReady: false` + `error` indicam mídia
em falta/ilegível.

## Exportação com verificação

| Método | Rota | Descrição |
|---|---|---|
| POST | `/export` | `{resolution?, fps?, quality?: "alta"\|"media"\|"leve"}` → `{jobId, statusUrl}` |
| GET | `/export/{jobId}` | Progresso + verificação |
| GET | `/export/{jobId}/file` | Descarregar MP4 |

Quando termina, o backend **abre e descodifica o ficheiro** (ffprobe + decode)
e devolve:

```json
{
  "jobId": "abc123", "status": "concluido", "progress": 1.0,
  "filetype": "MP4 (H.264/AAC)", "outputPath": "/caminho/backend/renders/abc123.mp4",
  "resolution": "1920x1080", "fps": 30, "duration": 9.5,
  "hasAudio": true, "filesize": 2408123,
  "verification": {"verified": true, "videoCodec": "h264", "audioCodec": "aac", ...}
}
```

`verification.verified: false` inclui `error` com o motivo (ex.: ficheiro
ilegível). O mesmo endpoint do editor (`/api/render/{id}`) também verifica.

## Lote atómico, legendas e comando em linguagem natural

| Método | Rota | Descrição |
|---|---|---|
| POST | `/ops` | Lote de operações NUMA transação do histórico (atómico) |
| POST | `/subtitles` | Legendas a partir de segmentos (`{segments, preset?, style?}`) |
| POST | `/titles` | Título animado (`{text, preset?, start?, dur?, style?}`) |
| GET | `/presets` | Catálogo de estilos: legendas, títulos animados, fontes Apple, animações |
| POST | `/command` | Comando em linguagem natural (`{text, useLLM?}`) sobre o projeto ativo |
| GET | `/subtitles/srt` | Exporta as legendas do projeto ativo em **SRT** |
| GET | `/subtitles/vtt` | Exporta as legendas do projeto ativo em **WebVTT** |
| POST | `/subtitles/import` | Importa SRT/VTT (`{srt, preset?, style?}`) para a trilha de texto |
| POST | `/ducking` | Ducking automático (música baixa com a fala) `{enable: true\|false}` |
| POST | `/api/voices/narrate` | Narração TTS: `{text, voiceId, translateTo?, addToProject?}` — 6 vozes PT-PT |
| GET | `/api/voices` | Catálogo das personagens (nome, género, idade) |
| GET | `/api/voices/avatar/{id}.svg` | Foto/avatar SVG de cada personagem |
| GET | `/exports` | Lista das exportações desta sessão do servidor |

### POST /ops — lote atómico

```json
{"ops": [
  {"action": "clip.add", "spec": {"kind": "video", "assetId": "a1", "dur": 4}},
  {"action": "clip.add", "spec": {"kind": "video", "assetId": "a1", "dur": 3}},
  {"action": "clip.transition", "id": "ab12cd34ef", "type": "fade", "dur": 0.4},
  {"action": "settings", "aspect": "9:16"},
  {"action": "subtitles", "segments": [{"start": 0, "end": 1.5, "text": "Olá"}], "preset": "tiktok"}
]}
```

Ações válidas (ver `GET /capabilities` → `actions`): `clip.add`, `clip.remove`,
`clip.move`, `clip.trim`, `clip.split`, `clip.duplicate`, `clip.update`,
`clip.transition`, `settings`, `duration`, `subtitles`, `titles`, `ducking`,
`narration` (`{text, voiceId, translateTo?, start?, volume?}` — sintetiza a
voz da personagem e adiciona à trilha de áudio).

**Atómico:** se qualquer operação falhar (400), NENHUMA é aplicada e o
histórico fica intacto. Em caso de sucesso, um único `undo` desfaz o lote
todo e a `revision` avança exatamente 1. Resposta: `{**estado, "notes": [...]}`.

### POST /subtitles — legendas estilizadas

```json
{"segments": [{"start": 0, "end": 1.5, "text": "Olá mundo"}],
 "preset": "tiktok",
 "style": {"color": "#ff0000"}}
```

`preset` (ver `GET /presets`): `bonito` | `tiktok` | `cinema` |
**`apple`** (SF Pro) | **`liquid-glass`** (vidro fosco Apple) |
`apple-rounded` | `apple-serif` (New York); campos de `style` sobrepõem o
preset. Cria clips de texto na trilha `text` (visíveis em `GET /state`);
estilos com `glass: true`, `bgRadius`, `borderColor`, `borderAlpha` para o
efeito **Liquid Glass**. Animações de texto: `fade`, `slide`, `pop`,
**`typewriter`** (máquina de escrever, estilo CapCut).

### POST /titles — títulos animados

```json
{"text": "VibeCut", "preset": "apple-title", "start": 0.0, "dur": 3.0,
 "style": {"size": 96}}
```

Presets: `apple-title` (SF Pro, pop), `liquid-glass` (vidro fosco), `lower-third`
(barra inferior em vidro), `capa` (serif New York). Sem `start`, entra no fim
da timeline. Aplicado com undo (uma transação). Também disponível em lote:
`{"action": "titles", "text": "...", "preset": "..."}` em `POST /ops`.

### POST /command — comando em linguagem natural

```json
{"text": "remove os silêncios", "useLLM": false,
 "analysis": {"silences": [{"start": 2, "end": 3.4}]},
 "segments": [{"start": 0, "end": 1.2, "text": "oi"}]}
```

- Motor local PT **sempre** disponível (offline, determinístico).
- `useLLM: true` tenta converter a instrução em operações com a chave do
  backend (opcional; sem rede/chave cai no motor local).
- O resultado é aplicado ao projeto ativo numa única transação (um `undo`
  desfaz tudo). Comando não reconhecido → 400 com sugestões.

### Narração — 6 vozes PT-PT (personagens)

```json
{"action": "narration", "text": "Bem-vindo ao VibeCut", "voiceId": "ana"}
```

Vozes (`GET /api/voices` ou `GET /capabilities` → `voices`):
`joao` (homem adulto), `ana` (mulher adulta), `miguel` (homem jovem),
`sofia` (mulher jovem), `tomas` (menino), `beatriz` (menina). Avatares em
`GET /api/voices/avatar/{id}.svg`. `translateTo` traduz antes de narrar
(Argos, offline). A síntese usa voz neural (edge-tts) e **precisa de
internet**; sem rede devolve 502 com mensagem clara.

### Nitidez, grão e cor LOG (filtros de vídeo)

Em `clip/update` → `patch.filters` (qualquer clip de vídeo):
- `"sharpness": 0..100` — nitidez (unsharp do FFmpeg; 50 ≈ suave)
- `"grain": 0..100` — grão de filme (noise)
- `"curve": "log"` — LOG → Rec.709 (recupera pretos/contraste de filmagens
  em log para a cor real)
- balanço de brancos: `"temperature"`, `"tint"` (−100..100) e `"autoWB"`
  (gray-world)

### Beleza (appearance fases 1–2 — retoque de pele e rosto)

Em `clip/update` → `patch.beauty` (clip de vídeo; todos os valores 0..100):
- `"retouch"` — suavização de pele limitada por máscara YCbCr (preserva olhos/boca)
- `"glow"` — lift suave dos realces
- `"sharpen"` — nitidez (mesmo unsharp do export)
- `"brightness"` / `"contrast"` — 50 = neutro
- `"warmth"` — 0 = frio, 100 = quente
- Fase 2 (rosto, deteção local MediaPipe até 3 rostos, remodelação máx. ±8%):
  `"slim"` (afinar rosto), `"jaw"` (mandíbula), `"eyeSize"` (olhos),
  `"noseW"` (nariz), `"lipFull"` (lábios)
- Fase 2 (maquilhagem): `"lipTint"`, `"blush"`, `"shadow"`

A preview usa um passe WebGL com a mesma máscara de pele do export FFmpeg
(gblur + geq + maskedmerge). **Nota:** os parâmetros de rosto/maquilhagem da
fase 2 são pré-visualização apenas (o export FFmpeg por ficheiro não replica
warps por rosto; o export frame-a-frame com landmarks em cache entra na fase 4).
Estado exposto em `state` → `tracks[].clips[].beauty`.

```json
{"op": "clip/update", "clipId": "c1",
 "patch": {"beauty": {"retouch": 45, "glow": 25, "sharpen": 30,
                      "brightness": 55, "contrast": 55, "warmth": 40}}}
```

### Sobreposições (trilha V2) — PiP e chroma key

```json
{"kind": "overlay", "assetId": "a1", "dur": 3,
 "x": 0.75, "y": 0.75, "scale": 0.3,
 "chroma": {"color": "#00b140", "similarity": 0.2, "blend": 0.1}}
```

`POST /clip/add` com `kind: "overlay"` cria um clip na trilha **V2**
(sobreposição): PiP (picture-in-picture), imagens ou **green screen**
(`chroma` remove a cor do fundo na exportação com `chromakey` do FFmpeg).
`muted: true` por omissão (áudio do overlay desligado); campos permitidos em
`clip/update`: `x`, `y`, `scale`, `chroma`, `muted`, `volume`, `fadeIn`,
`fadeOut`, `start`, `dur`, `srcIn`, `speed`, `fit`, `assetId`.

### POST /ducking — ducking automático

```json {"enable": true}
```

Marca **todos** os clips de áudio da trilha A1 com `duck: true`; na
exportação, a música baixa automaticamente quando há fala (áudio dos clips
de vídeo) via `sidechaincompress`. Reversível com `enable: false` ou undo.
Também disponível em lote: `{"action": "ducking", "enable": true}`.

### Legendas SRT/VTT — exportar e importar

- `GET /subtitles/srt` → texto `application/x-subrip` (pronto a guardar como `.srt`)
- `GET /subtitles/vtt` → texto `text/vtt` (pronto para `<track>` em HTML)
- `POST /subtitles/import` com `{"srt": "1\n00:00:00,000 --> 00:00:01,500\nOlá\n...",
  "preset": "liquid-glass"}` → cria as legendas na trilha de texto numa
  transação (aceita SRT e VTT, com ou sem ms de 3 dígitos).

### GET /capabilities — manifesto para agentes

```json
{"schema": "vibecut-agent/1", "revision": 0,
 "actions": ["clip.add", "clip.remove"],
 "clipKinds": {"video": {"patch": []}, "audio": {"patch": []}, "text": {"patch": []}, "overlay": {"patch": []}},
 "aspects": ["16:9", "9:16", "1:1", "4:5"], "resolutions": ["480", "720", "1080"],
 "fps": {"min": 24, "max": 60}, "transitions": [],
 "subtitlePresets": {"bonito": "Bonito", "tiktok": "TikTok", "cinema": "Cinema"},
 "undoRedo": {"maxHistory": 60}}
```

## Exemplo: sessão completa com curl

```bash
B=http://localhost:8557/api/agent

# 1. projeto novo
curl -s $B/project/new -H 'Content-Type: application/json' \
  -d '{"name":"anuncio","aspect":"9:16","fps":30}'

# 2. importar mídia (utilizador escolheu o ficheiro)
curl -s $B/media/import -F file=@clip.mp4

# 3. ler IDs estáveis do estado
curl -s $B/state | python -m json.tool

# 4. editar (todas reversíveis)
curl -s $B/clip/add -H 'Content-Type: application/json' \
  -d '{"kind":"video","assetId":"<assetId>","dur":3}'
curl -s $B/clip/update -H 'Content-Type: application/json' \
  -d '{"id":"<clipId>","patch":{"transition":{"type":"fade","dur":0.5}}}'
curl -s $B/clip/add -H 'Content-Type: application/json' \
  -d '{"kind":"text","text":"PROMOÇÃO","start":0.2,"dur":2.5,"y":0.2}'
curl -s $B/clip/split -H 'Content-Type: application/json' -d '{"id":"<clipId>","at":1.5}'

# 5. pré-visualização determinística
curl -s $B/preview | python -m json.tool

# 6. exportar e verificar
JOB=$(curl -s $B/export -H 'Content-Type: application/json' \
  -d '{"resolution":"1080","quality":"media"}' | python -c 'import json,sys;print(json.load(sys.stdin)["jobId"])')
curl -s $B/export/$JOB          # progresso + verificação
curl -s $B/export/$JOB/file -o saida.mp4

# 7. desfazer tudo, se quiseres
curl -s -X POST $B/undo
```

## Segurança e chaves de IA

- A API só escuta na tua máquina (arranca com `python run.py` na porta 8557;
  usa `VIBECUT_PORT` para outra porta). Não a exponhas à internet.
- As chaves de IA (OpenAI/Claude/Groq/OpenRouter/Gemini) ficam **só** em
  `backend/.env` — nunca no frontend, nunca em `localStorage`. O backend
  injeta-as nos pedidos aos fornecedores; o browser nunca as vê.
- Erros dos fornecedores são devolvidos com a mensagem original da API
  (ex.: "Incorrect API key provided…") para diagnóstico claro.

## Testes

```bash
cd vibecut/backend
pip install pytest httpx
python -m pytest tests/test_agent.py tests/test_agent_api.py tests/test_ai.py -v
```

69 testes da Agent API + IA (incluem atomicidade do lote, `state?since`,
legendas com presets e comando local sem rede).
