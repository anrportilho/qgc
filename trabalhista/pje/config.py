"""Configurações da automação PJe."""
import os
from pathlib import Path

# Página inicial de login do PJe TRT9 - 1º grau
URL_LOGIN = "https://pje.trt9.jus.br/primeirograu/login.seam"

# Host do PJe (onde o usuário cai depois de autenticado)
HOST_PJE = "pje.trt9.jus.br"

# Host do SSO do PDPJ (Keycloak)
HOST_SSO = "sso.cloud.pje.jus.br"

# Trechos de caminho que indicam que o usuário AINDA NÃO está logado
CAMINHOS_NAO_LOGADO = (
    "login.seam",
    "authenticatesso.seam",
    "logout",
    "loginsso",
)

# Tempo máximo (segundos) aguardando o usuário concluir o login
TEMPO_MAXIMO_LOGIN = 15 * 60

# Intervalo entre verificações (segundos)
INTERVALO_VERIFICACAO = 1.0

# Quantas verificações seguidas "logado" para confirmar (evita falso positivo em redirecionamentos)
CONFIRMACOES_NECESSARIAS = 2

# Navegadores instalados que serão tentados, em ordem
CANAIS_NAVEGADOR = ("chrome", "msedge")

# Perfil persistente do navegador da automação (mantém a sessão entre execuções)
PASTA_DADOS = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "PJeAutomacao"
PASTA_PERFIL = PASTA_DADOS / "perfil"
PASTA_DOWNLOADS = PASTA_DADOS / "downloads"
PASTA_DIAGNOSTICO = PASTA_DADOS / "diagnostico"

# Tempo máximo (segundos) aguardando o usuário resolver o captcha
TEMPO_MAXIMO_CAPTCHA = 10 * 60
