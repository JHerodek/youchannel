# YouChannel

App desktop para Windows que recebe vídeos brutos, processa tudo na sua máquina (transcrição, cortes, legendas, formato 9:16 e thumbnails), gera os metadados de SEO com um LLM por API e agenda a publicação no YouTube, Instagram Reels e TikTok.

Os vídeos ficam no seu computador. Só o upload final vai para a rede escolhida, e ao LLM vai apenas texto (transcrição e contexto).

> **Status:** em desenvolvimento. Ainda não há versão publicada. Quando houver, ela aparece na aba *Releases* deste repositório.

## Requisitos

- Windows 10 ou 11, 64 bits.
- Mínimo: CPU de 4 núcleos, 8 GB de RAM e 10 GB livres em disco. Não precisa de GPU.
- Internet para publicar nas redes, para o provedor de IA e para baixar o modelo de transcrição.
- Uma chave de API de um provedor de IA (Anthropic, OpenAI ou Google Gemini), informada em **Configurações**.

## Instalação

1. Abra a página de *Releases* do repositório e baixe o arquivo `YouChannel-Setup-<versão>.exe` da versão mais recente.
2. Execute o instalador. Ele não pede senha de administrador e instala só para o seu usuário.

### Aviso do SmartScreen

A v1 não tem certificado de assinatura de código. Por isso, o Windows pode mostrar a tela **"O Windows protegeu o seu PC"** na primeira execução. Para continuar:

1. Clique em **Mais informações**.
2. Clique em **Executar assim mesmo**.

Isso só é necessário na instalação. As atualizações seguintes são baixadas pelo próprio app.

### Antivírus

Alguns antivírus podem acusar falso positivo no motor local (`youchannel_engine.exe`), por ser um executável empacotado com PyInstaller. Se isso acontecer, o caminho é restaurar o arquivo a partir da quarentena e, se preferir, registrar uma exceção para a pasta de instalação do app. Relate o caso pelas *Issues* do repositório.

## Primeiros passos

O passo a passo está no [manual do usuário](docs/manual/MANUAL-DO-USUARIO.md). O tratamento de dados está em [privacidade](docs/manual/PRIVACIDADE.md).

## Atualizações

O app verifica novas versões ao abrir e a cada 6 horas. Quando uma versão nova termina de baixar, você recebe um aviso e ela é instalada ao fechar o app.

## Dados e logs

- Banco de dados, cópias de segurança e logs ficam em `%APPDATA%\YouChannel`.
- Os logs ficam em `%APPDATA%\YouChannel\logs`, com rotação de 10 MB por arquivo, e nunca guardam tokens nem chaves. O botão **Abrir pasta de logs** na tela inicial abre a pasta.

## Licença

O código do YouChannel ainda **não tem licença definida**: o repositório é público, mas não traz arquivo `LICENSE`. As dependências e seus avisos estão em [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

## Licença de terceiros: FFmpeg

O instalador traz o FFmpeg, em um build **GPL** (inclui `libx264`). Por isso, o instalador como um todo é distribuído sob a GPL.

- Projeto: <https://ffmpeg.org>
- Código-fonte do build usado: <https://github.com/FFmpeg-Builds/FFmpeg-Builds> (release `autobuild-2026-12-15-12-47`, que contém o código-fonte e os scripts de build correspondentes)
- A licença do FFmpeg fica na pasta de instalação, junto aos executáveis.

## Desenvolvimento

O projeto tem três partes:

| Pasta | O que é |
|---|---|
| `app/` | App desktop (Electron, React e TypeScript) |
| `engine/` | Motor local (Python, FastAPI, fila em SQLite) |
| `services/oauth-callback/` | Cloudflare Worker do callback OAuth |

Você precisa de Python 3.12 ou mais novo com [uv](https://docs.astral.sh/uv/), Node.js com [pnpm](https://pnpm.io/) e FFmpeg no `PATH`. No Linux, os testes de reenquadramento exigem também `libegl1` e `libgles2`.

Os comandos ficam no `Makefile`:

```bash
make install   # instala as dependências das três partes
make dev       # app em modo de desenvolvimento, com o motor (não verificado: exige tela)
make test      # testes; cobertura mínima de 80%
make lint      # ruff, mypy, eslint, prettier e tsc
make build     # gera o motor empacotado e o app
```

### Configuração

Para conectar contas em desenvolvimento, copie `.env.example` para `app/.env` e preencha. São identificadores públicos; os segredos dos apps ficam no Cloudflare Worker.

| Variável | Para que serve |
|---|---|
| `MAIN_VITE_GOOGLE_CLIENT_ID` | Conectar YouTube e Google Agenda |
| `MAIN_VITE_META_APP_ID` | Conectar Instagram |
| `MAIN_VITE_TIKTOK_CLIENT_KEY` | Conectar TikTok |
| `MAIN_VITE_OAUTH_CALLBACK_URL` | Endereço do callback (Meta e TikTok) |

A chave do provedor de IA não vai em variável: ela é informada no app e guardada no cofre do sistema.

O instalador é gerado só no CI Windows, pelo workflow `release.yml`. Para contribuir, veja [CONTRIBUTING.md](CONTRIBUTING.md); para os detalhes técnicos, [docs/manual/ARQUITETURA.md](docs/manual/ARQUITETURA.md).
