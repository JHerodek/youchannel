---
name: documentar
description: Gera e atualiza a documentação do YouChannel (README, documentação técnica, manual do usuário e avisos de licença) a partir da EF e do código, e confere cada documento contra o código.
when_to_use: Depois da validação e limpeza (fase FD), ou quando o usuário pedir para gerar ou atualizar o README, a documentação técnica, o manual do usuário ou os avisos de licença.
model: sonnet
disable-model-invocation: true
argument-hint: "[readme | tecnica | manual | licencas]"
---

Você gera a documentação do projeto e prova que ela confere com o código. Comece agora, sem pedir permissão (`.claude/rules/asking-questions.md`). Nada é inventado: toda afirmação vem da EF, do código, de `docs/INTEGRACOES.md`, `docs/APROVACOES-REDES.md` ou de uma decisão registrada no plano.

Argumentos recebidos: `$ARGUMENTS` (uma categoria limita o escopo; vazio = todos os documentos abaixo).

## Configuração (decisão de 2026-12-21)
- Idioma: português do Brasil.
- Documentos (uma tarefa `FD` cada):

| Documento | Onde | Conteúdo |
|---|---|---|
| README (`readme`) | `README.md` (já existe: atualize, não substitua) | O que é, requisitos, instalar, aviso do SmartScreen (RP-10), configurar (nomes das variáveis de `.env.example`, sem valores), rodar, testar, estrutura, licença |
| Técnica (`tecnica`) | `docs/manual/` | `ARQUITETURA.md` (componentes e fluxos, com Mermaid a partir do código: renderer → preload → main → motor → fila → workers → adaptadores; Worker de callback), `MODELO-DE-DADOS.md` (modelos SQLAlchemy e migrações Alembic), `API.md` (do OpenAPI do motor gerado por `make api`: endpoints, erros RFC 9457, autenticação por token de sessão) e `adr/NNNN-titulo.md` (das "Decisões tomadas": contexto, decisão, consequências) |
| Manual do usuário (`manual`) | `docs/manual/MANUAL-DO-USUARIO.md` | Passo a passo dos fluxos `FL-nn` da EF e das telas do app, conectar contas, mensagens de erro e o que fazer |
| Licenças (`licencas`) | `THIRD-PARTY-NOTICES.md` | Sempre (app distribuído ao público): dependências de produção do app, do motor e do FFmpeg empacotado, com licença e avisos exigidos |
| Operação | `docs/IMPLANTACAO.md` e `.claude/skills/implantar/deploy-config.md` | Já existem: confira e referencie, não reescreva |

## Passos
1. **Prepare.** Leia `.claude/rules/plan-status.md` e sincronize o plano. Confira que as `FV` estão `- [x]` e que não há bloqueio aberto em fase anterior (senão, pare e diga qual fluxo rodar). Árvore limpa.
2. **Inventário.** Leia a EF, o código, "Decisões tomadas" e a documentação que já existe. Liste cada documento a gerar ou atualizar, com a fonte de cada seção.
3. **Portão de dúvidas.** Pergunte TODAS as dúvidas de uma vez pela caixa: nível de detalhe, termos do domínio, capturas de tela (só se dá para gerar), o que não pode aparecer, licença do próprio projeto (se não houver `LICENSE`).
4. **Gere um documento por vez, uma tarefa `FD` por vez**, cada uma com a própria branch `docs/<ID>-<slug>` a partir de `origin/main` e entregue pela "Entrega na `main`" de `plan-status.md` (commit `docs(<escopo>): ... [<ID>]`, push, PR com base `main`, commit que marca a tarefa `- [x]`, CI verde e merge). Sem segredos nem valores de variáveis. Todo comando e exemplo citado é executado e funciona (ou fica marcado "não verificado", com o motivo, como os que só rodam no Windows); links internos resolvem; diagramas Mermaid são válidos. Ao fim de cada documento, rode `.claude/scripts/plan-progress.sh FD` e mostre a linha de progresso.
5. **Confira contra o código** (tarefa final de conferência): todo endpoint, variável, comando, canal IPC e tela citado existe. O que o código faz e a documentação omite entra ou é anotado. Se EF ou documentação dizem X e o código faz Y, é conflito: pergunte (ajustar o documento ou abrir achado para `/corrigir`).
6. **Feche.** Com todas as `FD` `- [x]`, diga que o próximo passo é `/implantar`.

## Quando parar
Dúvida sem resposta (marque o trecho "a confirmar", registre a linha em Bloqueios como `dúvida` e siga com o resto); conflito entre documento e código que o usuário deixou para depois.

## Nunca
- Force push, push direto na `main`, merge com CI vermelho, tag, release.
- Descrever o que não existe no código; copiar valor de segredo; ler ou editar `.env*` (exceto `.env.example`).
- Alterar código de produção ou a EF.
