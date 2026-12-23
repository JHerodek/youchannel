# YouChannel

App desktop para Windows que recebe vídeos brutos, processa tudo na sua máquina (transcrição, cortes, legendas, formato 9:16 e thumbnails), gera os metadados de SEO com um LLM por API e agenda a publicação no YouTube, Instagram Reels e TikTok.

Os vídeos ficam no seu computador. Só o upload final vai para a rede escolhida, e ao LLM vai apenas texto (transcrição e contexto).

> **Status:** em desenvolvimento. Ainda não há versão publicada. Quando houver, ela aparece na aba *Releases* deste repositório.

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

## Atualizações

O app verifica novas versões ao abrir e a cada 6 horas. Quando uma versão nova termina de baixar, você recebe um aviso e ela é instalada ao fechar o app.

## Dados e logs

- Banco de dados, cópias de segurança e logs ficam em `%APPDATA%\YouChannel`.
- Os logs ficam em `%APPDATA%\YouChannel\logs`, com rotação de 10 MB por arquivo, e nunca guardam tokens nem chaves. O botão **Abrir pasta de logs** na tela inicial abre a pasta.

## Licença de terceiros: FFmpeg

O instalador traz o FFmpeg, em um build **GPL** (inclui `libx264`). Por isso, o instalador como um todo é distribuído sob a GPL.

- Projeto: <https://ffmpeg.org>
- Código-fonte do build usado: <https://github.com/FFmpeg-Builds/FFmpeg-Builds> (release `autobuild-2026-12-15-12-47`, que contém o código-fonte e os scripts de build correspondentes)
- A licença do FFmpeg fica na pasta de instalação, junto aos executáveis.

## Desenvolvimento

O projeto tem três partes: `app/` (Electron, React e TypeScript), `engine/` (motor Python) e `services/oauth-callback/` (Cloudflare Worker do callback OAuth). Os comandos ficam no `Makefile`:

```bash
make install   # instala as dependências das três partes
make dev       # app em modo de desenvolvimento, com o motor
make test      # testes com cobertura mínima de 80%
make lint      # ruff, mypy, eslint, prettier e tsc
make build     # gera o motor empacotado e o app
```

O instalador é gerado só no CI Windows, pelo workflow `release.yml`. Para o contexto do projeto, veja `CLAUDE.md` e `docs/`.
