"""Abertura do navegador e detecção de login no PJe.

Toda chamada ao Playwright acontece dentro da thread de SessaoPJe; a interface
recebe notícias pela fila `eventos` (tuplas (tipo, mensagem)).
"""
from __future__ import annotations

import queue
import threading
import time
from urllib.parse import urlparse

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from . import config
from .consulta import ConsultaProcesso, Interrompido


def url_indica_logado(url: str) -> bool:
    """True se a URL é uma página interna do PJe (fora do login/SSO)."""
    try:
        p = urlparse(url)
    except ValueError:
        return False
    if p.scheme != "https" or (p.hostname or "").lower() != config.HOST_PJE:
        return False
    caminho = p.path.lower()
    if caminho in ("", "/"):
        return False
    return not any(trecho in caminho for trecho in config.CAMINHOS_NAO_LOGADO)


class SessaoPJe(threading.Thread):
    """Abre o navegador, aguarda o login e mantém a sessão aberta até `encerrar()`."""

    def __init__(self, eventos: queue.Queue):
        super().__init__(daemon=True)
        self.eventos = eventos
        self._parar = threading.Event()
        self._comandos: queue.Queue = queue.Queue()
        self.logado = False
        self.url_painel = ""

    # ---------- API para a interface ----------
    def encerrar(self) -> None:
        self._parar.set()

    def consultar(self, numero: str) -> None:
        """Pede a consulta de um processo (executada na thread do navegador)."""
        self._comandos.put(("consultar", numero))

    def _consultar(self, ctx, numero: str) -> None:
        consulta = ConsultaProcesso(ctx, self._avisar, self._parar.is_set, self.url_painel)
        try:
            self._avisar("consulta_ok", consulta.executar(numero))
        except Interrompido:
            pass
        except ValueError as e:
            self._avisar("consulta_erro", str(e))
        except Exception as e:  # noqa: BLE001 - mantém a sessão viva após falha na consulta
            try:
                pasta = consulta.salvar_diagnostico("erro")
                detalhe = f"\n\nDiagnóstico salvo em:\n{pasta}"
            except Exception:  # noqa: BLE001
                detalhe = ""
            self._avisar("consulta_erro", f"{e}{detalhe}")

    # ---------- internos ----------
    def _avisar(self, tipo: str, msg: str) -> None:
        self.eventos.put((tipo, msg))

    def _abrir_contexto(self, pw):
        config.PASTA_PERFIL.mkdir(parents=True, exist_ok=True)
        config.PASTA_DOWNLOADS.mkdir(parents=True, exist_ok=True)
        ultimo_erro = None
        for canal in config.CANAIS_NAVEGADOR:
            try:
                ctx = pw.chromium.launch_persistent_context(
                    user_data_dir=str(config.PASTA_PERFIL),
                    channel=canal,
                    headless=False,
                    no_viewport=True,
                    accept_downloads=True,
                    downloads_path=str(config.PASTA_DOWNLOADS),
                    args=["--start-maximized"],
                )
                self._avisar("status", f"Navegador aberto ({canal}).")
                return ctx
            except PlaywrightError as e:
                ultimo_erro = e
        raise RuntimeError(
            "Não foi possível abrir o Google Chrome nem o Microsoft Edge. "
            f"Verifique se um deles está instalado.\n\nDetalhe: {ultimo_erro}"
        )

    @staticmethod
    def _paginas_abertas(ctx):
        return [p for p in ctx.pages if not p.is_closed()]

    def _aguardar_login(self, ctx) -> bool:
        inicio = time.monotonic()
        confirmacoes = 0
        passou_pelo_sso = False

        while not self._parar.is_set():
            paginas = self._paginas_abertas(ctx)
            if not paginas:
                self._avisar("erro", "O navegador foi fechado antes do login.")
                return False

            urls = [p.url for p in paginas]
            if any((urlparse(u).hostname or "") == config.HOST_SSO for u in urls):
                if not passou_pelo_sso:
                    self._avisar("status", "Tela do PDPJ aberta. Aguardando login...")
                passou_pelo_sso = True

            if any(url_indica_logado(u) for u in urls):
                confirmacoes += 1
                if confirmacoes >= config.CONFIRMACOES_NECESSARIAS:
                    return True
            else:
                confirmacoes = 0

            if time.monotonic() - inicio > config.TEMPO_MAXIMO_LOGIN:
                self._avisar("erro", "Tempo esgotado aguardando o login.")
                return False

            # wait_for_timeout mantém o Playwright processando eventos do navegador
            try:
                paginas[0].wait_for_timeout(config.INTERVALO_VERIFICACAO * 1000)
            except PlaywrightError:
                time.sleep(config.INTERVALO_VERIFICACAO)
        return False

    def run(self) -> None:
        try:
            with sync_playwright() as pw:
                self._avisar("status", "Abrindo navegador...")
                ctx = self._abrir_contexto(pw)
                try:
                    pagina = ctx.pages[0] if ctx.pages else ctx.new_page()
                    pagina.goto(config.URL_LOGIN, wait_until="domcontentloaded")

                    # Se a sessão anterior ainda for válida, o PJe redireciona direto
                    # para o painel e a detecção abaixo confirma o login sozinha.
                    self._avisar("status", "Faça o login com o PDPJ no navegador.")
                    if self._aguardar_login(ctx):
                        self.logado = True
                        url = next(
                            (p.url for p in self._paginas_abertas(ctx) if url_indica_logado(p.url)),
                            "",
                        )
                        self._avisar("logado", url)

                        self.url_painel = url

                        # Mantém o navegador aberto e atende os comandos da interface
                        while not self._parar.is_set():
                            paginas = self._paginas_abertas(ctx)
                            if not paginas:
                                break
                            try:
                                comando, arg = self._comandos.get_nowait()
                            except queue.Empty:
                                try:
                                    paginas[0].wait_for_timeout(500)
                                except PlaywrightError:
                                    time.sleep(0.5)
                                continue
                            if comando == "consultar":
                                self._consultar(ctx, arg)
                        if not self._parar.is_set():
                            self._avisar("status", "Navegador fechado pelo usuário.")
                finally:
                    try:
                        ctx.close()
                    except PlaywrightError:
                        pass
        except Exception as e:  # noqa: BLE001 - qualquer falha vai para a tela
            self._avisar("erro", str(e))
        finally:
            self._avisar("fim", "")
