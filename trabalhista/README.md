# Automação PJe TRT9 — Trabalhista

Aplicativo desktop para Windows que automatiza tarefas no **PJe do TRT da 9ª Região (1º grau)**.

## Etapas

| Etapa | Descrição | Situação |
|-------|-----------|----------|
| 1 | Abrir o login do PJe, aguardar o login via PDPJ e detectar o usuário logado | ✅ Concluída |
| 2 | Consulta de processos (captcha resolvido manualmente pelo usuário) e download de arquivos | 🔜 Próxima |

## Como funciona (etapa 1)

1. O usuário clica em **Iniciar**.
2. O programa abre o Google Chrome (ou o Microsoft Edge, se o Chrome não existir) em
   `https://pje.trt9.jus.br/primeirograu/login.seam`.
3. O usuário entra com o **PDPJ** (SSO `sso.cloud.pje.jus.br`), com usuário/senha ou certificado digital.
4. O programa monitora a navegação. Quando o navegador sai das páginas de login/SSO e chega a uma
   página interna de `pje.trt9.jus.br`, a tela muda para **● LOGADO** e aparece um alerta de sucesso.
5. O navegador continua aberto e autenticado, para as próximas etapas.

O navegador da automação usa um **perfil próprio e persistente**, então a sessão é mantida entre execuções:

- Perfil: `%LOCALAPPDATA%\PJeAutomacao\perfil`
- Downloads: `%LOCALAPPDATA%\PJeAutomacao\downloads`

## Para o usuário final

Não é preciso instalar Python nem bibliotecas. O `PJeAutomacao.exe` já inclui tudo.

Requisitos:
- Windows 10 ou 11
- Google Chrome ou Microsoft Edge (o Edge já vem no Windows)
- PJeOffice instalado e em execução, se o login for com certificado digital

> Na primeira execução, o Windows SmartScreen pode exibir um aviso, porque o executável não é assinado.
> Clique em **Mais informações → Executar assim mesmo**.

## Para desenvolvimento

Requisito: Python 3.11+ (testado com 3.13).

```bat
py -m pip install -r requirements.txt
py app.py
```

### Gerar o executável

```bat
build.bat
```

O arquivo é gerado em `dist\PJeAutomacao.exe`. Esse é o único arquivo que precisa ser distribuído.

## Estrutura

```
trabalhista/
├── app.py            # Interface (Tkinter): botões Iniciar / Encerrar sessão e status
├── pje/
│   ├── config.py     # URLs, tempos de espera, pastas de perfil e downloads
│   └── sessao.py     # Controle do navegador (Playwright) e detecção de login
├── requirements.txt
└── build.bat         # Gera o .exe com PyInstaller
```

## Configuração

Os ajustes ficam em [`pje/config.py`](pje/config.py):

- `URL_LOGIN`: página inicial de login
- `TEMPO_MAXIMO_LOGIN`: tempo máximo de espera pelo login (padrão: 15 minutos)
- `CAMINHOS_NAO_LOGADO`: trechos de URL considerados "ainda não logado"
- `CANAIS_NAVEGADOR`: ordem de tentativa dos navegadores (`chrome`, `msedge`)
