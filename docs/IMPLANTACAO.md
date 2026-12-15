# Registro de implantação — YouChannel

Cada execução do `/implantar` acrescenta uma entrada. Produção = release pública no GitHub Releases.

## 2026-12-15 — v0.1.0 (rascunho, F1-3-T04)

- **Escopo:** só o rascunho `v0.1.0` pedido pela F1-3-T04, **sem release pública**. Decisão do usuário (FP-T01), porque 72 tarefas do plano seguem pendentes (Fases 2 a 6, FC-T00 e FV). As tarefas FP continuam pendentes.
- **Commit:** `73e53efa970371ec817e665e32d3c39979a7ec14` (`main`, merge do PR #20).
- **Tag:** `v0.1.0`, anotada. Enviada pelo usuário da máquina dele, porque o proxy git da sessão na nuvem recusou o push da tag (HTTP 403).
- **Correção antes da tag:** o `release.yml` falhava na verificação do FFmpeg. O hash fixado era o do `win64-gpl.zip`, mas a URL apontava para o `win64-gpl-shared.zip`. O PR #20 trocou a URL para o `win64-gpl.zip`, depois de o usuário conferir o hash na release oficial.
- **Migrações:** só a inicial (F1-2-T02), com `downgrade` e backup do SQLite antes de migrar.
- **Runs do CI:**
  - `release.yml` manual na branch do PR #20: run 49640065295, verde.
  - `release.yml` manual na `main`: run 49641121678, verde (instalador e smoke).
  - `release.yml` pela tag: run 49645642311, verde (instalador, smoke e rascunho).
- **Verificações:**
  - Release `v0.1.0`: **rascunho** (`draft=true`, não pública). O auto-update não a entrega.
  - Arquivos: `YouChannel-Setup-0.1.0.exe` (244.123.587 bytes), `YouChannel-Setup-0.1.0.exe.blockmap` e `latest.yml`. OK.
  - Smoke do instalador no runner Windows (instala com `/S`, abre o app, health check 200, fecha): verde no run 49645642311.
  - Atualização a partir de versão anterior: não se aplica (primeira versão).
- **Quem confirmou:** o usuário, pela caixa de perguntas (criar a tag `v0.1.0`), em 2026-12-15.
- **Despublicação:** não houve.
