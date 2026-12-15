# Configuração de implantação — YouChannel

Sem segredos neste arquivo. Valores desconhecidos ficam `[PREENCHER]`.

## Plataforma
- **Produção:** GitHub Releases do repositório `JHerodek/youchannel` (releases públicas).
- **Artefatos:** instalador NSIS `.exe` (electron-builder, Windows x64), `latest.yml` e `.blockmap` (usados pelo electron-updater).
- **Auto-update:** electron-updater com provider `github`.
- **Homologação:** não há (decisão do usuário). Pré-releases `vX.Y.Z-beta.N` podem ser adotadas depois.
- **Sistemas:** só Windows nesta versão.

## Ambientes
| Ambiente | Onde | Como chega |
|---|---|---|
| dev | máquina do desenvolvedor / nuvem Linux (`make dev`) | branch |
| CI | GitHub Actions: `ci.yml` (ubuntu, lint e testes) e `release.yml` (windows, build e smoke) | PR e tag |
| produção | máquina de cada usuário | release pública + auto-update |

## Comandos
- Build local: `make build`. Instalador: `make dist` (só no runner Windows).
- Disparo de produção: `git tag -a vX.Y.Z -m "..."` + `git push origin vX.Y.Z` → `release.yml`.
- Acompanhar: `gh run list --workflow release.yml`, `gh run watch <id>`.
- Conferir release: `gh release view vX.Y.Z --json isDraft,isPrerelease,assets`.

## Secrets do workflow (só conferir nomes com `gh secret list`)
- `GITHUB_TOKEN` (automático do Actions, com `contents: write`).
- Certificado de assinatura do Windows: `[PREENCHER]` — sem certificado, o instalador funciona mas exibe aviso do SmartScreen.
- Chave do LLM e client IDs OAuth: **não** entram no build se forem do usuário; se o app embarcar client IDs públicos, `[PREENCHER]` quais e como.

## Verificação em produção
- Release pública, não rascunho, com `.exe` e `latest.yml`.
- Job de smoke no `release.yml`: baixa o instalador publicado, instala em silêncio (`/S`), abre o app, espera `GET http://127.0.0.1:<porta>/api/v1/health` responder 200 e fecha. Comando exato: `[PREENCHER]` (criado na Fase 1).
- Atualização a partir da versão anterior: `[PREENCHER]` (como testar no runner).
- Tempo de observação após publicar (issues, relatos de erro): `[PREENCHER]`, sugerido 24 h.

## Plano de volta
1. `gh release edit vX.Y.Z --draft=true` (o auto-update para de oferecer a versão).
2. Usuários que já atualizaram: publicar `vX.Y.Z+1` com a correção ou com o código anterior (reverter os commits na `main` por PR).
3. Migração de banco: o app guarda o backup do SQLite feito antes de migrar; a versão de correção restaura ou aplica o `downgrade`. Detalhe: `[PREENCHER]` na Fase 1.
