---
paths:
  - "engine/src/youchannel_engine/publishers/**"
  - "engine/src/youchannel_engine/pipeline/metadata/**"
  - "engine/tests/contract/**"
  - "app/src/main/**"
---

# Integrações com redes sociais e LLM

- Cada rede tem um adaptador em `engine/src/youchannel_engine/publishers/` com a mesma interface (`Publisher` em `base.py`: `upload`, `schedule`, `status`). A coleta de métricas fica em `jobs/metricas.py` e a renovação de token, no main do Electron (`app/src/main/oauth/`). Lógica específica da rede não vaza para o scheduler.
- **Só APIs oficiais.** Nada de automação de navegador ou endpoints não documentados. Rede sem API oficial confirmada (ex.: Kwai) não é implementada sem decisão registrada na EF.
- **Publicação real exige confirmação do usuário.** O Claude nunca dispara upload real com conta real, nem em script de teste. Testes usam respostas gravadas (`engine/tests/contract/`). Um teste manual com conta real só acontece depois de pergunta pela caixa de perguntas.
- Tokens OAuth: guardados pelo main do Electron no cofre do sistema (`safeStorage`); o motor recebe o token por chamada e não o persiste. Nunca em log, SQLite ou arquivo.
- Respeite quotas e rate limits: retry com backoff exponencial e jitter, erros de quota viram estado `aguardando_quota` com nova tentativa agendada, nunca loop.
- Upload grande sempre resumable quando a API oferecer; o job retoma de onde parou após reinício do app.
- Ao LLM vai só texto (transcrição, título original, idioma, rede de destino). Nunca o vídeo nem o áudio.
- Limpeza de mídia: o arquivo processado só é apagado depois da confirmação de publicação em **todas** as redes agendadas para ele, e respeitando a configuração do usuário.
