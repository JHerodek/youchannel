---
name: testar-plataforma
description: Roda os testes de contrato dos adaptadores das redes sociais (YouTube, Instagram, TikTok e outras) do YouChannel contra respostas gravadas, e confere se os mocks estão coerentes com a documentação oficial. Use quando o usuário pedir para testar as integrações com as redes ou conferir um adaptador.
argument-hint: "[youtube | instagram | tiktok | facebook | linkedin | kwai]"
---

Teste os adaptadores de publicação sem tocar nas APIs reais.

Argumentos: `$ARGUMENTS` (uma rede; vazio = todas).

1. **Rode os testes de contrato:** `cd engine && uv run pytest tests/contract -k "$ARGUMENTS" -v` (sem `-k` se vazio). Os testes usam respostas gravadas em `engine/tests/contract/`; nenhuma chamada sai da máquina.
2. **Cubra os casos obrigatórios** de cada adaptador e liste os que faltam: upload resumable com retomada; token expirado → refresh; quota/rate limit → estado `aguardando_quota` com nova tentativa; erro de validação da rede (título longo, formato de vídeo) → mensagem clara; agendamento (nativo quando a rede suportar; senão pela fila local); consulta de status e métricas.
3. **Confira os mocks com a documentação oficial** quando o usuário pedir ou quando um teste citar um campo duvidoso: compare nomes de campos, limites (tamanho de título, descrição, hashtags, duração) e códigos de erro com a documentação oficial da rede. Não afirme nada sem a fonte; registre o link conferido no teste. Se não conseguir acessar a documentação, diga isso.
4. **Relate** por rede: testes passando/falhando, casos obrigatórios cobertos e faltando, divergências com a documentação (com link).
5. **Teste com conta real** só se o usuário pedir explicitamente: antes, pergunte pela caixa de perguntas (`.claude/rules/asking-questions.md`) mostrando conta, rede, vídeo e visibilidade (privado recomendado). Os tokens ficam com o usuário; você não os lê.

Nunca: publicar de verdade sem a confirmação acima, gravar token ou dado pessoal em fixture, ler `.env*`.
