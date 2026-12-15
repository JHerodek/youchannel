# Integrações — registro das APIs oficiais

Registro do que a documentação oficial de cada rede e de cada API diz, com fonte e trecho, para as tarefas de implementação. Quando a doc contradiz a EF, a tarefa para e pede `/especificar mudanca` (EF prevalece até a mudança).

Data da última conferência: 2026-12-15.

## Como ler

- **Fonte:** endereço oficial consultado.
- **Conferido:** `trecho` = o texto foi lido por ferramenta de busca que resume a página; o trecho citado deve ser conferido na página antes de depender dele em produção. `leitura` = a página foi lida inteira.
- **Não encontrado:** a informação não está na página consultada. Não é preenchida por suposição (EF-Q06: sem fonte, bloquear a rede ou o campo).

---

## YouTube Data API v3

### Limites de metadados (EF-Q06, RN-04)

| Campo | Limite | Fonte | Conferido |
|---|---|---|---|
| `snippet.title` | 100 caracteres; UTF-8, sem `<` e `>` | https://developers.google.com/youtube/v3/docs/videos | trecho |
| `snippet.description` | 5.000 caracteres; UTF-8, sem `<` e `>` | https://developers.google.com/youtube/v3/docs/videos | trecho |
| `snippet.tags[]` | Total de 500 caracteres, verificado antes da filtragem. Tags acima de 100 caracteres e tags de um caractere ASCII ou Latin-1 são descartadas sem erro; duplicadas também. O separador de espaço entre tags conta no total, e tags com espaço contam 2 caracteres a mais (aspas). | https://developers.google.com/youtube/v3/docs/videos | trecho |
| Hashtags (quantidade) | **Não encontrado** nas páginas consultadas. RN-04 pede limite de hashtags; sem fonte, a regra fica bloqueada (EF-Q06) até a doc ser localizada. | — | não encontrado |

### Cota (EF-Q08)

| Item | Valor | Fonte | Conferido |
|---|---|---|---|
| Cota padrão do projeto | 10.000 unidades por dia para os demais endpoints | https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits | trecho |
| `videos.insert` | Usa o bucket próprio de uploads: 1 unidade por chamada, com padrão de 100 uploads por dia e 100 por minuto por projeto | https://developers.google.com/youtube/v3/docs/videos/insert | trecho |
| Custo de `thumbnails.set` | **Não encontrado** na página consultada | https://developers.google.com/youtube/v3/docs/thumbnails/set | não encontrado |

### Agendamento: `status.publishAt` (EF-Q08, RN-07)

Fonte: https://developers.google.com/youtube/v3/docs/videos (`status.publishAt`).

- Formato: data e hora em ISO 8601.
- Só pode ser definido se `status.privacyStatus` for `private` e o vídeo nunca tiver sido publicado.
- Ao usar `videos.update` para definir `status.publishAt`, é preciso enviar também `status.privacyStatus` como `private`, mesmo que o vídeo já esteja privado.
- Agendar um horário no passado publica o vídeo imediatamente.

**Consequência para F2-3-T03:** o agendamento nativo do YouTube exige o vídeo em `private` no envio. Quando o agendamento nativo for usado, o adaptador envia o vídeo como privado com `publishAt` e o torna público no horário. Quando não for usado, o despacho do motor (F2-3-T04) publica no horário, sem `publishAt`.

### Visibilidade de projetos não verificados (EF-Q08)

- **Regra de 28/07/2020:** vídeos enviados por `videos.insert` de projetos de API não verificados criados após 28/07/2020 ficavam restritos a visualização privada até a auditoria.
- **Revogação em 02/11/2026:** o histórico de revisões da API informa que esses vídeos "are no longer restricted to private viewing mode" e que a mudança "reverses the policy announced on July 28, 2020". Projetos não verificados podem publicar vídeos públicos ou não listados dentro da cota padrão, sem auditoria.
- Fontes: https://developers.google.com/youtube/v3/revision_history ; https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits
- Conferido: `trecho`. A data e a regra foram lidas por resumo de busca; a frase exata deve ser conferida no histórico de revisões antes de a regra entrar em código.
- **Efeito no checklist:** `docs/APROVACOES-REDES.md` (seção Google, item G4 e "Consequência") ainda diz que a publicação pode ficar só privada até a auditoria. Esse texto está desatualizado em relação a esta fonte. A correção fica fora do escopo desta tarefa.

### Thumbnail (`thumbnails.set`, EF-Q08, RF-20)

Fonte: https://developers.google.com/youtube/v3/docs/thumbnails/set

- Envia uma capa personalizada para o vídeo, inclusive Shorts.
- Escopos aceitos (um deles): `youtube`, `youtubepartner`, `youtube.force-ssl`, `youtube.upload`.
- Tipos aceitos: `image/jpeg` e `image/png`.
- Tamanho: máximo de 50 MiB; mínimo de 4 bytes. Acima de 50 MiB, HTTP 413 `uploadTooLarge`. Para vídeos da categoria "Movies", o limite é de 2 MiB (HTTP 400 `invalidImage`).
- Corpo da requisição vazio; o binário vai para a URI de `/upload`.
- `onBehalfOfContentOwner` é exclusivo de parceiros de conteúdo (CMS). O YouChannel não é parceiro de conteúdo, então não usa esse parâmetro.
- Para Shorts, chamar só depois de `processingDetails.processingStatus` = `succeeded`; antes disso a capa pode não ser aplicada.

### Upload retomável (EF-Q08, RF-08, RF-27)

Fontes: https://developers.google.com/youtube/v3/guides/using_resumable_upload_protocol ; https://developers.google.com/youtube/v3/guides/uploading_a_video

- Retomada: a rede responde HTTP `308` (`Resume Incomplete`); o cabeçalho `Range` informa quantos bytes já foram recebidos.
- Consulta de estado: PUT vazio na URL de upload com `Content-Range: bytes */TAMANHO`.
- Retomada: novo PUT na mesma URL de upload, a partir do byte confirmado.
- **Não encontrado:** a doc não diz que o upload retomável é o padrão. Ela o apresenta como opção ("You can upload videos more reliably by using the resumable upload protocol"). O adaptador deve pedir `uploadType=resumable` explicitamente.
- O guia de Python da doc usa pedaços de múltiplos de 256 KB em conexões instáveis.

---

## Google OAuth para app instalado (EF-Q08, RF-07, RN-08)

Fonte: https://developers.google.com/identity/protocols/oauth2/native-app

- Apps de desktop (Windows, macOS e Linux) são recomendados com redirecionamento por loopback em `127.0.0.1`, em porta aleatória livre.
- PKCE é obrigatório: "Always use PKCE" ; `code_challenge` = SHA-256 do `code_verifier`, codificado em Base64URL sem preenchimento (método S256).
- Apps de desktop são clientes públicos. Na troca de código por token, `client_secret` aparece como **opcional**; a doc não diz que ele é obrigatório. Mesmo assim, RN-08 vale: se o segredo for usado, fica só em variável de ambiente, nunca no SQLite nem em log.

---

## Pendências desta conferência

1. Hashtags: quantidade máxima por publicação do YouTube não encontrada. Bloqueia o ajuste automático de hashtags (F2-2-T05) até achar a fonte.
2. Custo de quota de `thumbnails.set` não encontrado.
3. Texto exato da revogação de 02/11/2026 e dos limites de tags: conferir na página antes de implementar (`trecho`).
4. Checklist `docs/APROVACOES-REDES.md`: atualizar a parte de visibilidade do YouTube (fora do escopo desta tarefa).
