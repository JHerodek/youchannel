# Modelo de tarefa

Uma tarefa do arquivo `docs/tarefas/<fase ou subfase>.md` é um `###` por tarefa, **sem caixas** (o estado vive no índice do plano). Ela é pronta para executar quando tem todos estes campos:

- **ID, título, prioridade** (P0, P1, P2) e **dependências** (IDs).
- **Objetivo:** uma frase.
- **Requisito da EF:** IDs e o **trecho copiado** (regra e critério de aceite).
- **Contexto:** o que já existe e do que a tarefa depende.
- **Arquivos:** criar, alterar (caminhos reais) e **não tocar**.
- **Contratos:** assinaturas, formatos, campos e exemplos de entrada e saída.
- **Passos:** numerados, na ordem de execução.
- **Casos de borda e erros:** cada um com o comportamento esperado.
- **Padrão a seguir:** um arquivo do projeto como exemplo ("siga `src/...`").
- **Testes:** nome do teste e o que ele afirma (o teste cita o ID do requisito, ex.: `test_rf20_...`).
- **Verificação:** o comando exato e a saída esperada.
- **Não fazer:** o que está fora do escopo.
- **Agente:** `.claude/agents/<nome>` ou `nenhum`.
- **Dúvidas abertas:** vazio, ou a pergunta com opções e recomendada.
