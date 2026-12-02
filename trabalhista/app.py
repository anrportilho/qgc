"""Automação PJe TRT9 - login via PDPJ e consulta de processos de terceiros."""
import queue
import tkinter as tk
from tkinter import messagebox

from pje.processo import formatar_numero
from pje.sessao import SessaoPJe

NUMERO_EXEMPLO = "0000011-34.2026.5.09.0651"


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.eventos: queue.Queue = queue.Queue()
        self.sessao: SessaoPJe | None = None
        self.logado = False
        self.consultando = False

        root.title("Automação PJe - TRT9")
        root.geometry("500x360")
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.fechar)

        tk.Label(root, text="Automação PJe - TRT9 (1º grau)", font=("Segoe UI", 13, "bold")).pack(pady=(16, 4))
        tk.Label(root, text="Clique em Iniciar e faça login com o PDPJ no navegador.",
                 font=("Segoe UI", 9)).pack()

        self.indicador = tk.Label(root, text="●  Desconectado", fg="#b00020", font=("Segoe UI", 11, "bold"))
        self.indicador.pack(pady=(12, 4))

        self.status = tk.Label(root, text="Pronto.", font=("Segoe UI", 9), fg="#444",
                               wraplength=460, justify="center")
        self.status.pack()

        botoes = tk.Frame(root)
        botoes.pack(pady=12)
        self.btn_iniciar = tk.Button(botoes, text="Iniciar", width=14, font=("Segoe UI", 10, "bold"),
                                     bg="#1a73e8", fg="white", command=self.iniciar)
        self.btn_iniciar.pack(side="left", padx=6)
        self.btn_encerrar = tk.Button(botoes, text="Encerrar sessão", width=14, font=("Segoe UI", 10),
                                      state="disabled", command=self.encerrar)
        self.btn_encerrar.pack(side="left", padx=6)

        consulta = tk.LabelFrame(root, text=" Consulta de processo de terceiros ", font=("Segoe UI", 9))
        consulta.pack(fill="x", padx=18, pady=(4, 10))
        tk.Label(consulta, text="Número do processo:", font=("Segoe UI", 9)).pack(side="left", padx=(8, 4), pady=10)
        self.numero = tk.Entry(consulta, width=28, font=("Consolas", 10))
        self.numero.insert(0, NUMERO_EXEMPLO)
        self.numero.pack(side="left", padx=4)
        self.numero.bind("<Return>", lambda _e: self.consultar())
        self.btn_consultar = tk.Button(consulta, text="Consultar", width=11, font=("Segoe UI", 9, "bold"),
                                       state="disabled", command=self.consultar)
        self.btn_consultar.pack(side="left", padx=8)

        root.after(200, self._processar_eventos)

    # ------------------------------------------------------------------ ações
    def iniciar(self):
        if self.sessao and self.sessao.is_alive():
            return
        self.btn_iniciar.config(state="disabled")
        self.btn_encerrar.config(state="normal")
        self._set_indicador("●  Aguardando login...", "#c77700")
        self.sessao = SessaoPJe(self.eventos)
        self.sessao.start()

    def consultar(self):
        if not (self.logado and self.sessao and self.sessao.is_alive()) or self.consultando:
            return
        try:
            numero = formatar_numero(self.numero.get())
        except ValueError as e:
            messagebox.showwarning("Número inválido", str(e), parent=self.root)
            return
        self.numero.delete(0, "end")
        self.numero.insert(0, numero)
        self.consultando = True
        self._atualizar_botoes()
        self._set_indicador("●  Consultando...", "#c77700")
        self.sessao.consultar(numero)

    def encerrar(self):
        if self.sessao:
            self.sessao.encerrar()
        self.status.config(text="Encerrando...")

    def fechar(self):
        if self.sessao and self.sessao.is_alive():
            self.sessao.encerrar()
            self.sessao.join(timeout=5)
        self.root.destroy()

    # ------------------------------------------------------------------ tela
    def _set_indicador(self, texto, cor):
        self.indicador.config(text=texto, fg=cor)

    def _atualizar_botoes(self):
        pode = self.logado and not self.consultando
        self.btn_consultar.config(state="normal" if pode else "disabled")

    def _alerta(self, func, titulo, msg):
        self.root.deiconify()
        self.root.attributes("-topmost", True)
        func(titulo, msg, parent=self.root)
        self.root.attributes("-topmost", False)

    def _processar_eventos(self):
        try:
            while True:
                tipo, msg = self.eventos.get_nowait()
                if tipo == "status":
                    self.status.config(text=msg)
                elif tipo == "logado":
                    self.logado = True
                    self._atualizar_botoes()
                    self._set_indicador("●  LOGADO", "#0a7d22")
                    self.status.config(text="Usuário autenticado. Informe o número do processo e clique em Consultar.")
                    self._alerta(messagebox.showinfo, "PJe - Logado",
                                 "Login realizado com sucesso!\n\nVocê está LOGADO no PJe TRT9.")
                elif tipo == "captcha":
                    self._set_indicador("●  Aguardando captcha", "#c77700")
                    self.status.config(text=msg)
                elif tipo == "consulta_ok":
                    self.consultando = False
                    self._atualizar_botoes()
                    self._set_indicador("●  LOGADO", "#0a7d22")
                    self.status.config(text=msg.splitlines()[0])
                    self._alerta(messagebox.showinfo, "PJe - Consulta", msg)
                elif tipo == "consulta_erro":
                    self.consultando = False
                    self._atualizar_botoes()
                    self._set_indicador("●  LOGADO", "#0a7d22")
                    self.status.config(text="Falha na consulta.")
                    self._alerta(messagebox.showerror, "PJe - Erro na consulta", msg)
                elif tipo == "erro":
                    self.status.config(text=msg)
                    self._alerta(messagebox.showerror, "PJe - Erro", msg)
                elif tipo == "fim":
                    self.logado = False
                    self.consultando = False
                    self._atualizar_botoes()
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
