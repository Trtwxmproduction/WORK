# -*- coding: utf-8 -*-
"""ui.py - A janela do assistente.

Janela pequena e sempre visivel (topmost) com:
- botao de microfone (ou use o atalho global Ctrl+Alt+Espaco);
- caixa de texto para pedidos escritos;
- registo das acoes em tempo real;
- botao PARAR bem visivel;
- interruptor de voz e modo "so sugerir".
"""
import threading
import tkinter as tk
from tkinter import messagebox, scrolledtext

from config import CONFIG
from speak import alternar_mudo


class JanelaAssistente:
    def __init__(self, ao_enviar_pedido, ao_parar):
        self.ao_enviar_pedido = ao_enviar_pedido
        self.ao_parar = ao_parar

        self.root = tk.Tk()
        self.root.title("Assistente de PC - TRTWXM")
        self.root.geometry("420x580")
        self.root.attributes("-topmost", True)
        self.root.configure(bg="#1e1e2e")

        tk.Label(self.root, text="Assistente de PC", fg="#cdd6f4", bg="#1e1e2e",
                 font=("Segoe UI", 14, "bold")).pack(pady=(10, 4))

        # ---- Linha do microfone ----
        self.botao_micro = tk.Button(
            self.root, text="\U0001F3A4 Falar  (Ctrl+Alt+Espa\u00e7o)",
            command=self._carregar_botao_micro,
            bg="#89b4fa", fg="#1e1e2e", font=("Segoe UI", 11, "bold"),
            relief="flat", padx=10, pady=6)
        self.botao_micro.pack(pady=4)

        # ---- Linha de texto ----
        linha_texto = tk.Frame(self.root, bg="#1e1e2e")
        linha_texto.pack(fill="x", padx=10, pady=4)
        self.campo_texto = tk.Entry(linha_texto, font=("Segoe UI", 11))
        self.campo_texto.pack(side="left", fill="x", expand=True, ipady=4)
        self.campo_texto.bind("<Return>", self._carregar_enviar)
        tk.Button(linha_texto, text="Enviar", command=self._carregar_enviar,
                  bg="#a6e3a1", fg="#1e1e2e", font=("Segoe UI", 10, "bold"),
                  relief="flat", padx=10).pack(side="left", padx=(6, 0))

        # ---- Interruptores ----
        linha_opcoes = tk.Frame(self.root, bg="#1e1e2e")
        linha_opcoes.pack(fill="x", padx=10)
        self.var_voz = tk.BooleanVar(value=CONFIG["VOICE_ENABLED"])
        tk.Checkbutton(linha_opcoes, text="Falar em voz alta", variable=self.var_voz,
                       command=self._carregar_voz, bg="#1e1e2e", fg="#cdd6f4",
                       selectcolor="#313244", activebackground="#1e1e2e").pack(side="left")
        self.var_sugerir = tk.BooleanVar(value=CONFIG["SUGGEST_ONLY"])
        tk.Checkbutton(linha_opcoes, text="Modo s\u00f3 sugerir (pedir aprova\u00e7\u00e3o)",
                       variable=self.var_sugerir, command=self._carregar_sugerir,
                       bg="#1e1e2e", fg="#cdd6f4", selectcolor="#313244",
                       activebackground="#1e1e2e").pack(side="left", padx=(12, 0))

        # ---- Registo das acoes ----
        self.caixa_log = scrolledtext.ScrolledText(
            self.root, state="disabled", bg="#11111b", fg="#cdd6f4",
            font=("Consolas", 9), wrap="word")
        self.caixa_log.pack(fill="both", expand=True, padx=10, pady=8)

        # ---- Botao PARAR ----
        self.botao_parar = tk.Button(
            self.root, text="\u25A0 PARAR (Esc 3\u00d7 = emerg\u00eancia)",
            command=self._carregar_parar,
            bg="#f38ba8", fg="#1e1e2e", font=("Segoe UI", 12, "bold"),
            relief="flat", pady=8)
        self.botao_parar.pack(fill="x", padx=10, pady=(0, 10))

    # ---------- acoes dos botoes (via root.after, seguras em threads) ----------

    def _carregar_enviar(self, evento=None):
        texto = self.campo_texto.get().strip()
        if not texto:
            return
        self.campo_texto.delete(0, "end")
        self.log("Voc\u00ea: " + texto)
        threading.Thread(target=self.ao_enviar_pedido, args=(texto,), daemon=True).start()

    def _carregar_botao_micro(self):
        threading.Thread(target=self.ao_enviar_pedido, args=("\u0000MICRO",), daemon=True).start()

    def _carregar_parar(self):
        self.log("\u25A0 PARAR premido.")
        self.ao_parar()

    def _carregar_voz(self):
        alternar_mudo(not self.var_voz.get())

    def _carregar_sugerir(self):
        CONFIG["SUGGEST_ONLY"] = self.var_sugerir.get()
        if CONFIG["SUGGEST_ONLY"]:
            self.log("\U0001F6E1 Modo s\u00f3 sugerir: cada passo pedir\u00e1 a sua aprova\u00e7\u00e3o.")

    # ---------- metodos chamados por outras threads ----------

    def log(self, texto):
        self.root.after(0, self._log_na_interface, texto)

    def _log_na_interface(self, texto):
        self.caixa_log.configure(state="normal")
        self.caixa_log.insert("end", texto + "\n")
        self.caixa_log.see("end")
        self.caixa_log.configure(state="disabled")

    def pedir_confirmacao(self, descricao):
        """Pergunta ao utilizador, mesmo quando chamado de outra thread."""
        resultado = {"ok": False}
        evento = threading.Event()

        def na_interface():
            resultado["ok"] = messagebox.askyesno(
                "Confirmar a\u00e7\u00e3o", descricao + "\n\nExecutar?", parent=self.root)
            evento.set()

        self.root.after(0, na_interface)
        evento.wait()
        return resultado["ok"]

    def run(self):
        self.root.mainloop()
