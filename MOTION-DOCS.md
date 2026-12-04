# VibeCut — Motion Graphics (documentação)

Aplicável às duas variantes: **web** (`vibe/vibecut-editor-b58ff3`) e **desktop PWA** (`vibe/vibecut-desktop-b58ff3`). Ambas partilham o mesmo motor de animação (`vibecut-motion-core.js`) e o mesmo modelo de dados, pelo que a pré-visualização e a exportação são consistentes entre si.

## 1. Keyframes

- Selecione um clipe (vídeo, áudio, gráfico ou texto) e abra **🎛 Ajustes → ◆ Animação (keyframes)**.
- Propriedades animáveis: posição X/Y (%), escala, rotação, opacidade, volume (vídeo/áudio), máscara X/largura (vídeo).
- **◆ + keyframe na agulha** cria um keyframe no tempo atual do clipe (atalho: tecla `K`). Se a propriedade ainda não tiver animação, é criada com o valor estático atual.
- Os keyframes aparecem como **losangos 💛** no clipe na linha do tempo (quando o clipe está selecionado). Arraste-os para ajustar o tempo; edite tempo/valor por números no inspetor.
- **copiar / colar** copia um keyframe (valor + curva) para a agulha noutro clipe ou tempo. **reset** remove toda a animação da propriedade.
- Antes do primeiro keyframe e depois do último, o valor mantém-se constante (hold).

## 2. Curvas de animação

Por keyframe: `linear`, `ease-in`, `ease-out`, `ease-in-out` e **cubic Bézier** (com 4 puxadores editáveis e pré-visualização da curva no inspetor). A avaliação é determinística (bisseção com 24 iterações) e é a mesma função na pré-visualização e na exportação.

## 3. Caminhos de movimento

No inspetor de vídeo ou formas: **🛣 Caminho de movimento → + pontos**. Os pontos são editáveis por deslizadores (X/Y %), com opções **orientar ao caminho** e **inverter caminho**. O caminho é avaliado por comprimento de arco e desenhado pelo mesmo código na exportação.

## 4. Texto animado

- **Animação por unidade**: por caractere, palavra ou linha, com **escalonamento (stagger)** ajustável.
- Tipografia: fonte, negrito, itálico, tamanho, espaçamento (tracking), entrelinha, alinhamento, cor, contorno, sombra e caixa de fundo com opacidade.
- Modelos prontos (biblioteca → botões ✨): Título, Lower third, End card, Créditos, Legenda, Callout e Logo reveal — todos criam camadas editáveis com keyframes (não vídeo achatado). As posições usam percentagens, por isso funcionam em 16:9, 9:16, 1:1 e 4:5.

## 5. Camadas gráficas

Faixa **G1** com retângulos, elipses, linhas e setas: posição, tamanho, rotação, preenchimento, contorno, raio de canto, opacidade, **modos de mistura** (normal, multiplicar, ecrã, sobrepor), desfoque de movimento (por amostragem temporal), ocultar/bloquear, duplicar, ordenar camadas e alinhar ao centro H/V. O botão **⌗ Guias** mostra centro e margens de segurança apenas na pré-visualização (nunca são exportados).

## 6. Máscaras, recorte e caminhos (vídeo)

- **Máscara** retangular ou elíptica por clipe, com posição, tamanho, suavização (feather) e rotação — animável via keyframes de máscara.
- **Recorte (crop)** nas 4 bordas.
- Composição com o motor de canvas: o que vê na pré-visualização é exatamente o que é gravado na exportação.

## 7. Áudio — beats

No clipe de áudio: **♪ Marcar na agulha** adiciona marcadores de beat (visíveis como traços brancos no clipe). Edite ou remova-os no inspetor. Não é usado nenhum serviço externo. (Deteção automática de beats não está implementada.)

## 8. Exportação e limitações conhecidas

- A exportação é uma gravação em tempo real do canvas (MediaRecorder). Como o exportador desenha com as mesmas funções da pré-visualização, keyframes, curvas, caminhos, máscaras, formas, blend modes e animação de texto são exportados fielmente.
- **Limitações**: MP4 depende do navegador (Chrome/Edge); WebM é o fallback. O desfoque de movimento é por amostragem temporal (3 amostras), não um motion blur por frame verdadeiro. Não há importação de SVG (evitada por segurança). Fontes usam as do sistema — se o dispositivo não tiver a fonte, o navegador substitui-a. Avisos específicos aparecem no diálogo de exportação.

## 9. Testes

Abrir `tests/mg-tests.html` (da raiz da variante web) num navegador: valida interpolação, curvas Bézier, caminhos, migração de projetos legados, dados mal formados, save/reopen e avisos de exportação.

## 10. Compatibilidade

Projetos antigos (JSON ou autosave local) continuam a funcionar: a migração preenche automaticamente os novos campos com valores por omissão e preserva todos os dados existentes.


## 📱 Interface móvel (novidade)

Em ecrãs até 899 px de largura o editor muda para uma disposição touch-first:

- **Barra inferior** com 📼 Mídia, 🎵 Áudio, 🅣 Texto, ✨ Efeitos e 🖼 Tela
- **Folhas inferiores** (bottom sheets) deslizantes para mídia, ajustes e formato; feche com ✕ ou puxando para baixo
- **Formato rápido** (16:9, 9:16, 1:1, 4:5) em pílulas por cima da pré-visualização; 9:16 é o formato para Reels/TikTok/Stories
- Ao tocar num clipe da linha do tempo, a folha de **ajustes** abre com as definições desse clipe
- Zoom da linha do tempo com botões 🔍− / 🔍＋, para além do cursor
- Áreas seguras do ecrã (notch/barra do sistema) respeitadas; botões com no mínimo 44 px

No computador nada muda: o layout de 3 colunas mantém-se e o modo móvel só ativa abaixo de 900 px.


## 🔄 Rotação e extração de áudio (novidade)

- **Rodar vídeo**: seletor de rotação no clipe de vídeo (↺/↻ 90°, 180°) e botão 🔄 Rodar na barra de ações móvel; o enquadramento adapta-se automaticamente a 90°/270°
- **Extrair áudio**: botão 🎵 Extrair áudio cria um clipe de áudio na faixa A1 alinhado ao clipe de vídeo e silencia o som original do vídeo
- **Barra de ações do clipe (móvel)**: ao tocar num clipe aparece uma barra com ✂ Dividir, 🔄 Rodar, 🎵 Extrair áudio (vídeo), ⧉ Duplicar, 🎛 Ajustes e 🗑 Apagar

Limitações: o áudio extraído não segue o clipe de vídeo se este for arrastado depois (re-extraia ou mova na faixa A1); a rotação é em passos de 90°.


## 🎨 Color Studio (novidade)

Estúdio de cor dedicado, num painel próprio (botão 🎨 Color Studio; no telemóvel, separador 🎨 Cor na barra inferior). Não interfere com a timeline.

- **Correção básica**: exposição, contraste, realces, sombras, brancos, pretos, temperatura, tint, saturação, vibrance, balanço de brancos neutro
- **Cor e tonalidade**: preto e branco com tom e contraste, duotone/Colorize, bi-color (sombras/realces), bleach bypass, solarização, luz solar, skylight, filtros graduados (ND, nevoeiro, quente)
- **Looks criativos**: glamour glow (com cor), soft focus, halation, nevoeiro, grão de filme, vinheta com suavidade
- **LUT**: importação de ficheiros .cube 3D com controlo de mistura
- **Presets**: 12 pontos de partida (Natural, Warm Beauty, Cool Editorial, Vintage Film, Bleach Bypass, Glamour Glow, P&B, Midnight, Indian Summer, Graduado ND, Duotone, Cross Process) + presets próprios guardados no navegador (guardar, renomear, duplicar, eliminar). São pontos de partida, não reproduções exatas de presets Nik.
- **Sessão**: antes/depois, força global, reset, copiar/colar graduação, aplicar a todos os clipes, undo/redo

## Implementação e limites

- Processamento por pixel num canvas intermédio (480 px na pré-visualização, até 1280 px na exportação), sempre igual em todas as frames (sem cintilação)
- Preview e exportação usam o mesmo código (paridade); a qualidade máxima aplica-se só na exportação
- Ajustes locais por máscara de rosto/sujeito/fundo não são suportados por este motor — os efeitos aplicam-se ao clipe inteiro
- LUTs 1D não são suportadas; apenas .cube 3D


## 🎯 Ferramentas de análise de cor (novidade)

Dentro do Color Studio, por baixo da pré-visualização:

- **Histograma R·G·B + luminância** atualizado a cada ajuste, para ver onde estão as cores e a exposição
- **WB automático**: toque em 🎯 WB automático e depois numa zona neutra (cinza/branco com detalhe) da imagem — o editor calcula a correção de temperatura e tint e aplica-a ao clipe. Zonas pretas/brancas puras são rejeitadas com aviso.
