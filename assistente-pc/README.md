# Assistente de PC TRTWXM (estilo "Skydive")

Assistente para Windows 10/11, em Python, que VÊ o ecrã, OUVE o que diz,
FALA consigo e EXECUTA tarefas no PC por si: clica, escreve, usa atalhos
e abre programas, sempre explicando em voz alta o que está a fazer.

    Ver -> Pensar -> Agir -> Verificar

---

## 1. O que precisa

- Windows 10 ou 11
- Python 3.10 ou mais recente
- Microfone (só se quiser falar; também aceita texto escrito)
- Uma chave de API de um modelo com visão (ex.: OpenAI)

## 2. Instalação passo a passo (sem saber programar)

1. Instale o Python: vá a https://www.python.org/downloads/ , descarge e
   instale. MUITO IMPORTANTE: na primeira janela do instalador, marque a
   caixa "Add python.exe to PATH" antes de clicar em Install.

2. Descarge esta pasta (botão Code -> Download ZIP) e extraia-a, por
   exemplo em Documentos.

3. Abra a pasta extraida, clique na barra de endereço, escreva cmd e
   prima Enter. Abre-se uma janela preta (a consola) já na pasta certa.

4. Na janela preta, escreva e prima Enter (espere terminar):

       pip install -r requirements.txt

5. Crie o ficheiro de configuração: copie o ficheiro ".env.example",
   cole na mesma pasta e mude-lhe o nome para ".env". Abra-o com o
   Bloco de Notas e ponha a sua chave de API em API_KEY=sua-chave-aqui.
   Guarde e feche. NUNCA partilhe este ficheiro nem o publique online.

6. Para arrancar o assistente, na janela preta escreva:

       python main.py

   Aparece uma janela pequena sempre visível. Está pronto.

## 3. Como usar

- Escrever: escreva o pedido na caixa de texto e prima Enviar (ou Enter).
- Falar: prima o atalho Ctrl+Alt+Espaço, fale o pedido e pare de falar.
  O assistente transcreve e começa a tarefa.
- Voz: pode ouvir cada passo em português. Desligue com a caixa
  "Falar em voz alta".
- Modo só sugerir: marque a caixa "Modo só sugerir" e o assistente mostra
  cada passo e espera a sua aprovação antes de executar.

## 4. Parar o assistente

- Botão PARAR (vermelho) na janela, OU
- Tecla de emergência: prima Esc 3 vezes seguidas. Interrompe TUDO de imediato.

## 5. Segurança

- Ações sensíveis (apagar ficheiros, enviar mensagens ou emails, pagar,
  instalar software, mudar definições do sistema) pedem SEMPRE
  confirmação por botão e são anunciadas por voz.
- Limite de 30 passos e de 5 minutos por tarefa (mudável no .env).
- O assistente nunca guarda nem repete palavras-passe ou dados bancários.
- Todas as ações e capturas ficam registadas nas pastas "logs" e
  "captures". Pode apagá-las quando quiser; não saem do seu PC.

## 6. Três testes simples para validar

1. Abre o Bloco de Notas e escreve olá:
       No campo de texto escreva: Abre o Bloco de Notas e escreve olá
   Esperado: abre o Bloco de Notas, escreve "olá" e diz "Tarefa concluída".

2. Abre a Calculadora e faz 25 vezes 4:
       Escreva: Abre a Calculadora e faz 25 vezes 4
   Esperado: abre a Calculadora, faz a conta e o resultado no ecrã é 100.

3. Diz-me o que está no ecrã:
       Escreva: Diz-me o que está no ecrã
   Esperado: o assistente descreve o que vê, por voz e no registo.

## 7. Transformar num único .exe

Na janela preta da pasta do projeto:

    pip install pyinstaller
    pyinstaller --noconsole --onefile --name AssistentePC main.py

O ficheiro AssistentePC.exe fica na pasta "dist". Leve-o para onde
quiser, mas leve junto o ficheiro ".env" (na mesma pasta do .exe).

## 8. Estrutura dos ficheiros

    main.py       junta tudo e faz o ciclo ver -> pensar -> agir -> verificar
    vision.py     captura o ecrã e compara antes/depois
    listen.py     grava o microfone e transcreve (Whisper)
    speak.py      fala em português de Portugal (edge-tts)
    brain.py      pede a próxima ação ao modelo com visão, em JSON
    actions.py    clica, escreve, rola, abre programas (pyautogui)
    safety.py     emergência, limites, ações sensíveis e registo
    config.py     lê o ficheiro .env
    ui.py         a janela com micro, texto, registo e PARAR

## 9. Problemas comuns

- "pip não é reconhecido": reinstale o Python marcando "Add to PATH".
- Não ouve nada: verifique o microfone em Definições -> Privacidade -> Microfone.
- O teclado global não funciona: execute a consola como Administrador.
- "Falha ao contactar o modelo": a chave da API está vazia ou errada no .env.
- O rato mexe-se sozinho e não para: Esc 3 vezes, ou empurre o rato para
  um canto do ecrã (fail-safe do pyautogui).

---

Feito pela equipa TRTWXM PRODUCTION. Use com atenção: o assistente mexe
no seu PC a sério. Fique por perto enquanto ele trabalha.
