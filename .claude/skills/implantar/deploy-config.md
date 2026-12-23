# Configuração de implantação do YouChannel

Confirmado no projeto (`CLAUDE.md`, `.github/workflows/`, `app/electron-builder.yml`):

- **Tipo de entrega:** aplicativo desktop Windows. Instalador `.exe` (electron-builder, alvo NSIS, `publish: github`), auto-update com electron-updater.
- **Release:** GitHub Releases, criada como rascunho pelo `release.yml` (runner Windows) na tag `v*`; publicar o rascunho é um passo à parte. Pré-release (`-beta.N`) é o canal de teste.
- **Motor:** empacotado com PyInstaller (`engine/youchannel_engine.spec`) pelo mesmo build.
- **Serviço de callback OAuth:** Cloudflare Worker em `services/oauth-callback/`, deploy pelo `oauth-callback.yml` (manual, `workflow_dispatch`; hoje só existe o environment `oauth-callback-teste`). Ele é a única parte em produção permanente; deploy dele também só pelo `/implantar`.
- **Segredos:** chave do LLM, client secrets OAuth e chaves de assinatura só em variáveis de ambiente (GitHub Actions secrets para o CI). Nunca em arquivo.
- **Verificação do instalador:** baixar o `.exe` da release, conferir tamanho e assinatura (quando houver), e confirmar que o `latest.yml` aponta para a versão nova.

## Rollout
Canal de teste (pré-release) antes da release pública. Critério para avançar: smoke do canal de teste passou em máquina limpa.

## Plano de volta
Retirar a release mais nova do canal de atualização (marcar como pré-release ou excluir o asset `latest.yml`) e republicar a anterior. Não há migração de dados do usuário sem volta: a migração Alembic precisa de downgrade.

## Runbook curto
- Ver logs do app: pasta de dados do usuário (`%APPDATA%`), logs do motor e do main.
- Restaurar dados: o banco SQLite é local ao usuário; o backup é cópia do arquivo antes da migração.
- Quem avisar: o usuário responsável pelo projeto.

## Não verificado
- Assinatura de código do instalador (depende de certificado): `[PREENCHER]` até existir.
- Tempo de janela de observação: `[PREENCHER]`.
