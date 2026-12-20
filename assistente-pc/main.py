# -*- coding: utf-8 -*-
"""main.py - Arranque do assistente de PC.

Junta tudo no ciclo "ver -> pensar -> agir -> verificar":
1. O utilizador escreve um pedido ou fala (Ctrl+Alt+Espaco).
2. vision.py captura o ecra.
3. brain.py decide a proxima acao em JSON.
4. safety.py valida limites e acoes sensiveis.
5. actions.py executa com pyautogui.
6. vision.py confirma o resultado, e o ciclo repete ate terminar.

Paragem de emergencia: Esc 3 vezes seguidas, ou o botao PARAR.
"""
import threading
import time

import safety
from actions import AcaoFalhou, executar
from brain import AcaoInvalida, decidir_proxima_acao
from config import CONFIG
from listen import gravar_do_micro, instalar_atalho_global, transcrever
from safety import (STOP_EVENT, LimiteAtingido, ParagemEmergencia, e_acao_sensivel,
                    log_action, verificar_limites)
from speak import falar
from ui import JanelaAssistente
from vision import capturar_ecra, ecras_diferentes


class Assistente:
    def __init__(self, ui):
        self.ui = ui

    # ---------- entrada por voz ----------

    def pedido_por_voz(self):
        try:
            self.ui.log("\U0001F3A4 Estou a ouvir...")
            falar("Estou a ouvir.")
            caminho = gravar_do_micro()
            texto = transcrever(caminho)
            if not texto:
                self.ui.log("N\u00e3o ouvi nada. Tente de novo.")
                falar("N\u00e3o ouvi nada.")
                return
            self.ui.log("Disse: " + texto)
            self.executar_tarefa(texto)
        except Exception as e:
            self.ui.log("Erro ao ouvir: %s" % e)

    # ---------- tarefa ----------

    def executar_tarefa(self, pedido):
        if pedido == "\u0000MICRO":
            threading.Thread(target=self.pedido_por_voz, daemon=True).start()
            return
        threading.Thread(target=self._ciclo, args=(pedido,), daemon=True).start()

    def _ciclo(self, pedido):
        STOP_EVENT.clear()
        inicio = time.time()
        historico = []
        erro_anterior = ""
        log_action("TAREFA", "Novo pedido: " + pedido)
        falar("Vou tratar disso.")
        try:
            for passo in range(CONFIG["MAX_STEPS"]):
                verificar_limites(passo, inicio)

                # 1. VER
                imagem, _ = capturar_ecra(etiqueta="antes-%d" % passo)

                # 2. PENSAR (com uma segunda chance se o JSON vier invalido)
                try:
                    acao = decidir_proxima_acao(imagem, pedido, historico, erro_anterior)
                except AcaoInvalida:
                    erro_anterior = "acao anterior invalida"
                    acao = decidir_proxima_acao(imagem, pedido, historico, erro_anterior)
                erro_anterior = ""

                self.ui.log("Passo %d: %s" % (passo + 1, acao.get("thought", acao["type"])))
                if acao.get("say"):
                    falar(acao["say"])
                historico.append({"passo": passo + 1, "acao": acao["type"],
                                  "pensamento": acao.get("thought", "")})

                # 3. FIM?
                if acao["type"] == "done":
                    self.ui.log("\u2705 Conclu\u00eddo: " + acao.get("resumo", ""))
                    falar("Tarefa conclu\u00edda.")
                    return
                if acao["type"] == "fail":
                    self.ui.log("\u274C N\u00e3o consegui: " + acao.get("motivo", ""))
                    falar("N\u00e3o consegui fazer. Preciso da sua ajuda.")
                    return

                # 4. SEGURANCA: confirmar acoes sensiveis e o modo so sugerir
                descricao = "%s: %s" % (acao["type"], {k: v for k, v in acao.items()
                                                       if k not in ("thought", "say")})
                if e_acao_sensivel(pedido + " " + str(acao)):
                    self.ui.log("\u26A0\uFF0F A\u00e7\u00e3o sens\u00edvel detetada: pedir confirma\u00e7\u00e3o.")
                    if not self.ui.pedir_confirmacao("A\u00e7\u00e3o sens\u00edvel\n" + descricao):
                        self.ui.log("Cancelado por si.")
                        falar("Cancelei a a\u00e7\u00e3o.")
                        return
                elif CONFIG["SUGGEST_ONLY"]:
                    if not self.ui.pedir_confirmacao("Modo s\u00f3 sugerir\n" + descricao):
                        self.ui.log("Passo recusado.")
                        falar("Sem problema, n\u00e3o executei.")
                        return

                # 5. AGIR
                try:
                    executar(acao)
                except AcaoFalhou as e:
                    erro_anterior = str(e)
                    self.ui.log("\u26A0\uFF0F Falhou: %s. Vou tentar de outra forma." % e)
                    falar("Essa a\u00e7\u00e3o falhou. Vou tentar de outra forma.")
                    continue

                # 6. VERIFICAR
                imagem_depois, _ = capturar_ecra(etiqueta="depois-%d" % passo)
                mudanca = ecras_diferentes(imagem, imagem_depois)
                self.ui.log("Ecr\u00e3 mudou %.1f%%." % mudanca)
                historico[-1]["resultado"] = "mudou %.1f%%" % mudanca

            falar("Cheguei ao limite de passos. Preciso da sua ajuda.")
            self.ui.log("\u26A0\uFF0F Limite de passos atingido.")

        except ParagemEmergencia:
            self.ui.log("\U0001F6D1 PARAGEM DE EMERG\u00CANCIA. Tudo parado.")
            falar("Paragem de emerg\u00eancia.")
        except LimiteAtingido as e:
            self.ui.log("\u23F9 %s" % e)
            falar("Parei: %s. Precisa de ajustar os limites no ficheiro .env." % e)
        except AcaoInvalida as e:
            self.ui.log("\u274C O modelo n\u00e3o devolveu a\u00e7\u00f5es v\u00e1lidas: %s" % e)
            falar("N\u00e3o estou a conseguir falar com o modelo. Verifique a chave da API.")
        except Exception as e:
            self.ui.log("\u274C Erro inesperado: %s" % e)
            falar("Ocorreu um erro. Preciso da sua ajuda.")
        finally:
            log_action("TAREFA", "Fim do pedido: " + pedido)


def main():
    # 1. Seguranca: detetor global de Esc x3
    safety.instalar_paragem_emergencia()

    assistente = Assistente(None)

    def ao_enviar(texto):
        assistente.executar_tarefa(texto)

    def ao_parar():
        STOP_EVENT.set()
        log_action("UI", "Botao PARAR premido")

    # 2. Interface
    ui = JanelaAssistente(ao_enviar, ao_parar)
    assistente.ui = ui

    # 3. Atalho global do microfone
    instalar_atalho_global(lambda: assistente.executar_tarefa("\u0000MICRO"))

    ui.log("Assistente pronto.")
    ui.log("- Escreva um pedido e prima Enviar, ou")
    ui.log("- prima %s para falar." % CONFIG["HOTKEY"])
    ui.log("- PARAR: botao vermelho ou Esc 3 vezes seguidas.")
    ui.log("- Sem chave de API, o cerebro nao funciona: veja o README.")

    ui.run()


if __name__ == "__main__":
    main()
