"""Etapa 2: consulta de processo de terceiros e tratamento do captcha.

Fluxo:
  1. Clica no binóculo "Consulta Processos de Terceiros".
  2. Preenche o campo "Número do processo" e clica em Pesquisar.
  3. Na tabela de resultados, clica no link do processo (abre em nova aba).
  4. Clica na opção que contém "1º grau".
  5. Se aparecer captcha, espera o usuário preencher e confirmar; senão segue direto.

Tudo aqui roda na thread do Playwright (SessaoPJe).
"""
from __future__ import annotations

import re
import time
from datetime import datetime
from typing import Callable

from playwright.sync_api import Error as PlaywrightError

from . import config
from .processo import formatar_numero, somente_digitos

RE_TERCEIROS = re.compile(r"consulta\s+(de\s+)?processos?\s+de\s+terceiros", re.I)
RE_PESQUISAR = re.compile(r"^\s*pesquisar\s*$", re.I)
RE_1_GRAU = re.compile(r"1\s*[º°ªo]\s*grau", re.I)

# Script executado em cada frame para localizar um captcha visível.
JS_CAPTCHA = r"""
() => {
  const visivel = e => {
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 2 && r.height > 2 && s.visibility !== 'hidden' && s.display !== 'none';
  };
  const re = /captcha/i;
  const marcado = e => {
    const attrs = [e.id, e.getAttribute('name'), e.getAttribute('class'), e.getAttribute('src'),
                   e.getAttribute('alt'), e.getAttribute('placeholder'), e.getAttribute('data-placeholder'),
                   e.getAttribute('aria-label'), e.getAttribute('formcontrolname')].join(' ');
    return re.test(attrs) ||
      !!e.closest('[id*="captcha" i],[class*="captcha" i],[formcontrolname*="captcha" i]');
  };
  const imagens = [...document.querySelectorAll('img,canvas')].filter(e => visivel(e) && marcado(e));
  const campos = [...document.querySelectorAll('input:not([type=hidden])')]
                   .filter(e => visivel(e) && marcado(e));
  const tokens = [...document.querySelectorAll(
      'textarea[name="g-recaptcha-response"],textarea[name="h-captcha-response"],input[name="cf-turnstile-response"]')];
  return {
    presente: imagens.length > 0 || campos.length > 0,
    preenchido: campos.some(c => (c.value || '').trim().length >= 3) || tokens.some(t => (t.value || '').length > 20),
  };
}
"""

# Iframes de widgets de captcha conhecidos (só contam se estiverem visíveis e com tamanho de widget).
HOSTS_WIDGET = ("google.com/recaptcha/api2/anchor", "recaptcha.net/recaptcha/api2/anchor",
                "hcaptcha.com/captcha", "challenges.cloudflare.com")


class ConsultaErro(Exception):
    pass


class Interrompido(Exception):
    pass


class ConsultaProcesso:
    def __init__(self, ctx, avisar: Callable[[str, str], None], deve_parar: Callable[[], bool],
                 url_painel: str = ""):
        self.ctx = ctx
        self.avisar = avisar
        self.deve_parar = deve_parar
        self.url_painel = url_painel

    # ------------------------------------------------------------------ utilidades
    def _paginas(self):
        return [p for p in self.ctx.pages if not p.is_closed()]

    def _pausa(self, segundos: float):
        if self.deve_parar():
            raise Interrompido()
        paginas = self._paginas()
        try:
            if paginas:
                paginas[-1].wait_for_timeout(segundos * 1000)
                return
        except PlaywrightError:
            pass
        time.sleep(segundos)

    def _esperar(self, condicao, timeout: float, intervalo: float = 0.5):
        fim = time.monotonic() + timeout
        while True:
            try:
                r = condicao()
            except PlaywrightError:
                r = None
            if r:
                return r
            if time.monotonic() >= fim:
                return None
            self._pausa(intervalo)

    @staticmethod
    def _visivel(loc):
        loc = loc.filter(visible=True).first
        return loc if loc.count() > 0 else None

    def _achar(self, fabricas, paginas=None):
        """Primeiro elemento visível entre as estratégias, nas páginas dadas (mais recentes primeiro)."""
        for pg in reversed(paginas or self._paginas()):
            for fabrica in fabricas:
                try:
                    loc = self._visivel(fabrica(pg))
                except PlaywrightError:
                    loc = None
                if loc:
                    return pg, loc
        return None

    def _clicar_e_seguir(self, pagina, loc, espera_nova: float = 3.0):
        """Clica e devolve a página resultante (nova aba, se abrir uma; senão a mesma)."""
        antes = set(self._paginas())
        loc.scroll_into_view_if_needed(timeout=5000)
        loc.click(timeout=10000)
        nova = self._esperar(lambda: next((p for p in self._paginas() if p not in antes), None),
                             espera_nova, 0.25)
        pg = nova or pagina
        try:
            pg.wait_for_load_state("domcontentloaded", timeout=30000)
        except PlaywrightError:
            pass
        if nova:
            nova.bring_to_front()
        return pg

    def salvar_diagnostico(self, etapa: str) -> str:
        pasta = config.PASTA_DIAGNOSTICO / f"{datetime.now():%Y%m%d-%H%M%S}-{etapa}"
        pasta.mkdir(parents=True, exist_ok=True)
        for i, pg in enumerate(self._paginas(), 1):
            try:
                pg.screenshot(path=str(pasta / f"aba{i}.png"), full_page=True)
                (pasta / f"aba{i}.html").write_text(pg.content(), encoding="utf-8")
                (pasta / f"aba{i}.url.txt").write_text(pg.url, encoding="utf-8")
            except PlaywrightError:
                pass
        return str(pasta)

    # ------------------------------------------------------------------ passos
    def _abrir_consulta_terceiros(self):
        self.avisar("status", "Abrindo 'Consulta Processos de Terceiros'...")
        estrategias = [
            lambda p: p.get_by_role("link", name=RE_TERCEIROS),
            lambda p: p.get_by_role("button", name=RE_TERCEIROS),
            lambda p: p.locator('[mattooltip*="Terceiros" i], [aria-label*="Terceiros" i], '
                                '[title*="Terceiros" i], [ng-reflect-message*="Terceiros" i]'),
            lambda p: p.locator('a:has(.fa-binoculars), button:has(.fa-binoculars), '
                                'a:has([class*="binoculars"]), button:has([class*="binoculars"])'),
            lambda p: p.locator('.fa-binoculars, [class*="binoculars"]'),
        ]
        achado = self._esperar(lambda: self._achar(estrategias), 10)
        if not achado and self.url_painel:
            # O usuário pode ter saído do painel: volta para ele e tenta de novo.
            pg = self._paginas()[0]
            pg.goto(self.url_painel, wait_until="domcontentloaded")
            achado = self._esperar(lambda: self._achar(estrategias), 20)
        if not achado:
            raise ConsultaErro("Não encontrei o ícone do binóculo 'Consulta Processos de Terceiros'.")
        pg, loc = achado
        return self._clicar_e_seguir(pg, loc)

    def _campo_numero(self, pg):
        estrategias = [
            lambda p: p.locator('input[data-placeholder="Número do processo"]'),
            lambda p: p.locator('input[data-placeholder*="mero do processo" i], '
                                'input[placeholder*="mero do processo" i]'),
            lambda p: p.get_by_label(re.compile(r"n[úu]mero do processo", re.I)),
        ]
        achado = self._esperar(lambda: self._achar(estrategias, [pg]) or self._achar(estrategias), 30)
        if not achado:
            raise ConsultaErro("Não encontrei o campo 'Número do processo'.")
        return achado

    def _preencher_numero(self, numero_fmt: str):
        pg, campo = self._campo_numero(self._paginas()[-1])
        self.avisar("status", f"Preenchendo o número {numero_fmt}...")
        alvo = somente_digitos(numero_fmt)
        # Tenta com o número formatado; se a máscara do campo bagunçar, digita só os dígitos.
        for texto in (numero_fmt, alvo):
            campo.click()
            campo.fill("")
            campo.press_sequentially(texto, delay=40)
            if somente_digitos(campo.input_value()) == alvo:
                return pg, campo
        raise ConsultaErro(f"O campo não aceitou o número informado (ficou '{campo.input_value()}').")

    def _pesquisar(self, pg, campo):
        self.avisar("status", "Pesquisando...")
        achado = self._achar([lambda p: p.get_by_role("button", name=RE_PESQUISAR),
                              lambda p: p.locator('button:has-text("Pesquisar"), '
                                                  'input[type=submit][value*="Pesquisar" i]')], [pg])
        if achado:
            return self._clicar_e_seguir(*achado)
        campo.press("Enter")
        return pg

    def _abrir_processo(self, pg, numero_fmt: str):
        """Clica no link do processo na tabela de resultados (abre em nova aba)."""
        self.avisar("status", "Abrindo o processo na lista de resultados...")
        # Ex.: <a target="_blank" href="/consultaprocessual/detalhe-processo/0000011-34.2026.5.09.0651">
        estrategias = [
            lambda p: p.locator(f'a[href*="detalhe-processo/{numero_fmt}"]'),
            lambda p: p.locator(f'a[href*="detalhe-processo/{somente_digitos(numero_fmt)}"]'),
            # O aria-label do link contém "Número do processo: <número>"
            lambda p: p.get_by_role("link", name=re.compile(re.escape(numero_fmt))),
        ]
        achado = self._esperar(lambda: self._achar(estrategias, [pg]), 30)
        if not achado:
            raise ConsultaErro(f"O processo {numero_fmt} não apareceu na lista de resultados. "
                               "Verifique se o processo existe.")
        return self._clicar_e_seguir(*achado)

    def _escolher_1_grau(self, pg):
        self.avisar("status", "Selecionando a opção '1º grau'...")
        # Primeiro, elementos clicáveis / dentro de diálogos e listas de resultado;
        # o texto solto fica por último (o cabeçalho do PJe pode conter "1º grau").
        fortes = [
            lambda p: p.locator('mat-dialog-container, [role=dialog], .cdk-overlay-pane')
                       .get_by_text(RE_1_GRAU),
            lambda p: p.get_by_role("button", name=RE_1_GRAU),
            lambda p: p.get_by_role("option", name=RE_1_GRAU),
            lambda p: p.get_by_role("radio", name=RE_1_GRAU),
            lambda p: p.get_by_role("menuitem", name=RE_1_GRAU),
            lambda p: p.locator('table, mat-table, mat-list, mat-nav-list, mat-card, mat-radio-group')
                       .get_by_text(RE_1_GRAU),
            lambda p: p.get_by_role("link", name=RE_1_GRAU),
        ]
        fracas = [lambda p: p.get_by_text(RE_1_GRAU)]
        achado = (self._esperar(lambda: self._achar(fortes, [pg]), 20)
                  or self._esperar(lambda: self._achar(fracas, [pg]), 3))
        if not achado:
            return None
        return self._clicar_e_seguir(*achado)

    # ------------------------------------------------------------------ captcha
    def _estado_captcha(self, pg) -> dict:
        estado = {"presente": False, "preenchido": False}
        for frame in pg.frames:
            try:
                url = frame.url.lower()
                if any(h in url for h in HOSTS_WIDGET):
                    caixa = frame.frame_element().bounding_box()
                    if caixa and caixa["width"] > 50 and caixa["height"] > 50:
                        estado["presente"] = True
                    continue
                r = frame.evaluate(JS_CAPTCHA)
                estado["presente"] |= r["presente"]
                estado["preenchido"] |= r["preenchido"]
            except PlaywrightError:
                continue
        return estado

    def _tratar_captcha(self, pg) -> bool:
        """Devolve True se havia captcha (e foi resolvido), False se não havia."""
        # Dá um tempo para a página (e um possível captcha) carregar.
        if not self._esperar(lambda: self._estado_captcha(pg)["presente"], 8):
            return False

        pg.bring_to_front()
        self.avisar("captcha", "Captcha detectado: preencha o captcha no navegador e confirme.")
        inicio = time.monotonic()
        ausente_seguidas = 0
        avisou_preenchido = False
        while True:
            if pg.is_closed():
                raise ConsultaErro("A aba do processo foi fechada antes de resolver o captcha.")
            e = self._estado_captcha(pg)
            if e["presente"]:
                ausente_seguidas = 0
                if e["preenchido"] and not avisou_preenchido:
                    self.avisar("captcha", "Captcha preenchido. Aguardando confirmação/validação...")
                    avisou_preenchido = True
                elif not e["preenchido"] and avisou_preenchido:
                    # Campo foi limpo (ex.: captcha errado e recarregado)
                    self.avisar("captcha", "Captcha ainda pendente: preencha novamente no navegador.")
                    avisou_preenchido = False
            else:
                ausente_seguidas += 1
                if ausente_seguidas >= 3:
                    return True
            if time.monotonic() - inicio > config.TEMPO_MAXIMO_CAPTCHA:
                raise ConsultaErro("Tempo esgotado aguardando o preenchimento do captcha.")
            self._pausa(1)

    # ------------------------------------------------------------------ fluxo
    def executar(self, numero: str) -> str:
        numero_fmt = formatar_numero(numero)
        self._abrir_consulta_terceiros()
        pg, campo = self._preencher_numero(numero_fmt)
        pg = self._pesquisar(pg, campo)
        pg = self._abrir_processo(pg, numero_fmt)
        pg_grau = self._escolher_1_grau(pg)
        if pg_grau is None:
            if not self._estado_captcha(self._paginas()[-1])["presente"]:
                raise ConsultaErro("A opção '1º grau' não apareceu depois de abrir o processo.")
            pg_grau = self._paginas()[-1]
        teve_captcha = self._tratar_captcha(pg_grau)
        try:
            pg_grau.wait_for_load_state("networkidle", timeout=15000)
        except PlaywrightError:
            pass
        msg = "Captcha resolvido. " if teve_captcha else "Sem captcha. "
        return f"{msg}Processo {numero_fmt} aberto no 1º grau.\n{pg_grau.url}"
