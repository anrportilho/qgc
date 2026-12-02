"""Automação PJe TRT9 - Etapa 1: login via PDPJ e detecção de usuário logado."""
import queue
import tkinter as tk
from tkinter import messagebox

from pje import config
from pje.sessao import SessaoPJe


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.eventos: queue.Queue = queue.Queue()
        self.sessao: SessaoPJe | None = None

        root.title("Automação PJe - TRT9")
        root.geometry("460x240")
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.fechar)

        tk.Label(root, text="Automação PJe - TRT9 (1º grau)", font=("Segoe UI", 13, "bold")).pack(pady=(18, 4))
        tk.Label(root, text="Clique em Iniciar e faça login com o PDPJ no navegador.",
                 font=("Segoe UI", 9)).pack()

        self.indicador = tk.Label(root, text="●  Desconectado", fg="#b00020", font=("Segoe UI", 11, "bold"))
        self.indicador.pack(pady=(16, 4))

        self.status = tk.Label(root, text="Pronto.", font=("Segoe UI", 9), fg="#444", wraplength=420)
        self.status.pack()

        botoes = tk.Frame(root)
        botoes.pack(pady=16)
        self.btn_iniciar = tk.Button(botoes, text="Iniciar", width=14, font=("Segoe UI", 10, "bold"),
                                     bg="#1a73e8", fg="white", command=self.iniciar)
        self.btn_iniciar.pack(side="left", padx=6)
        self.btn_encerrar = tk.Button(botoes, text="Encerrar sessão", width=14, font=("Segoe UI", 10),
                                      state="disabled", command=self.encerrar)
        self.btn_encerrar.pack(side="left", padx=6)

        root.after(200, self._processar_eventos)

    def iniciar(self):
        if self.sessao and self.sessao.is_alive():
            return
        self.btn_iniciar.config(state="disabled")
        self.btn_encerrar.config(state="normal")
        self._set_indicador("●  Aguardando login...", "#c77700")
        self.sessao = SessaoPJe(self.eventos)
        self.sessao.start()

    def encerrar(self):
        if self.sessao:
            self.sessao.encerrar()
        self.status.config(text="Encerrando...")

    def fechar(self):
        if self.sessao and self.sessao.is_alive():
            self.sessao.encerrar()
            self.sessao.join(timeout=5)
        self.root.destroy()

    def _set_indicador(self, texto, cor):
        self.indicador.config(text=texto, fg=cor)

    def _processar_eventos(self):
        try:
            while True:
                tipo, msg = self.eventos.get_nowait()
                if tipo == "status":
                    self.status.config(text=msg)
                elif tipo == "logado":
                    self._set_indicador("●  LOGADO", "#0a7d22")
                    self.status.config(text="Usuário autenticado no PJe. Navegador mantido aberto.")
                    self.root.deiconify()
                    self.root.attributes("-topmost", True)
                    messagebox.showinfo("PJe - Logado",
                                        "Login realizado com sucesso!\n\nVocê está LOGADO no PJe TRT9.",
                                        parent=self.root)
                    self.root.attributes("-topmost", False)
                elif tipo == "erro":
                    self.status.config(text=msg)
                    messagebox.showerror("PJe - Erro", msg, parent=self.root)
                elif tipo == "fim":
                    self._set_indicador("●  Desconectado", "#b00020")
                    self.btn_iniciar.config(state="normal")
                    self.btn_encerrar.config(state="disabled")
        except queue.Empty:
            pass
        self.root.after(200, self._processar_eventos)


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
