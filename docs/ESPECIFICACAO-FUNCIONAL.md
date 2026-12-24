# Especificação Funcional — YouChannel

## 1. Identificação
| Projeto | Versão | Data | Autor | Aprovador | Status |
|---|---|---|---|---|---|
| YouChannel | 1.7 | 2026-12-23 | Claude Code (`/especificar`) | JHerodek (usuário, pela caixa de perguntas) | Aprovada |

## 2. Objetivo e contexto
**Problema.** Criador de conteúdo que publica vídeos curtos (Shorts, Reels, TikTok) e longos gasta tempo repetindo o mesmo trabalho manual para cada rede: transcrever, escrever título, descrição e hashtags, recortar, legendar, reenquadrar para 9:16, gerar capa e agendar em cada plataforma.

**Quem usa.** Um criador de conteúdo por instalação, num PC Windows.

**Resultado esperado.** O usuário arrasta o vídeo bruto (ou uma pasta) para o app; o app processa tudo localmente (transcrição, edição, legendas, 9:16, thumbnails), gera os metadados de SEO por rede com um LLM (só texto) e agenda a publicação nas redes conectadas, nos horários de pico, sem o vídeo sair da máquina, exceto no upload final para a rede escolhida.

## 3. Escopo
- **Dentro:**
  1. Núcleo: arrastar e soltar arquivos e pastas, fila em lote, transcrição local, metadados por rede via LLM, revisão ou modo 100% automático.
  2. Publicação: YouTube, Instagram Reels e TikTok por APIs oficiais; calendário com horários de pico; cross-posting simultâneo ou com intervalos; visão em calendário e lista; logs de status; limpeza de arquivos após a confirmação de publicação.
  3. Edição automática: legendas dinâmicas queimadas, corte de silêncios, 16:9 → 9:16 com rastreamento de rosto/assunto, thumbnails.
  4. Redes extras e métricas: Facebook, LinkedIn, Kwai (só com API oficial) e painel de métricas básicas.
  5. Agenda e retorno do público: compromissos (gravações, reuniões, parcerias, prazos) com sincronização bidirecional com o Google Agenda; aba de análise dos comentários dos vídeos (críticas, sugestões, temas sugeridos, o que melhorar, perguntas), no YouTube e no Instagram (o TikTok não tem API oficial de leitura para o criador, EF-Q36).
- **Fora (explícito):** macOS e Linux; versão web; armazenamento em nuvem; multiusuário e equipes; automação de navegador ou endpoints não documentados das redes; envio de vídeo ou áudio ao LLM.

## 4. Atores e perfis de acesso
| Ator | Descrição |
|---|---|
| Usuário | Única pessoa que usa a instalação. Acesso total ao app. |
| Rede social (YouTube, Instagram, TikTok, …) | Sistema externo que recebe o upload e devolve estado e métricas. |
| Provedor do LLM | Sistema externo que recebe só texto e devolve os metadados e a análise de comentários. |
| Google Agenda | Sistema externo com a agenda "YouChannel" do usuário, sincronizada com os compromissos e publicações do app. |
| GitHub Releases | Origem do instalador e das atualizações. |

## 5. Glossário
| Termo | Significado |
|---|---|
| Vídeo bruto | Arquivo original importado pelo usuário. Nunca é alterado. |
| Item | Registro de um vídeo bruto no app, com estado, transcrição, derivados e publicações. |
| Derivado | Arquivo gerado a partir do bruto (corte, 9:16, legendado, thumbnail). |
| Publicação | Envio de um derivado a uma conta de uma rede, com metadados e data/hora. |
| Job | Unidade de trabalho da fila do motor (transcrever, gerar metadados, editar, gerar thumbnail, publicar). |
| Modo revisão | Publicações só são agendadas após aprovação do usuário. |
| Modo automático | Publicações são agendadas sem aprovação. |
| Horário de pico | Dia da semana e hora sugeridos para publicar numa rede. |
| Cross-posting | Publicar o mesmo item em várias redes, ao mesmo tempo ou com intervalos. |
| Motor | Processo Python local (`engine/`) com a API em `127.0.0.1` e a fila. |
| Compromisso | Evento do usuário que não é publicação: gravação, reunião, parceria, prazo ou outro. |
| Agenda "YouChannel" | Agenda própria criada pelo app na conta Google do usuário; a única que o app lê e grava. |
| Análise de comentários | Classificação dos comentários pelo LLM e resumo por vídeo e do canal por período. |

## 6. Requisitos funcionais
| ID | Descrição | Prioridade | Regras ligadas | Critério de aceite (Dado/Quando/Então) | Status |
|---|---|---|---|---|---|
| RF-01 | Importar vídeos arrastando arquivos ou pastas para a janela (pastas varridas recursivamente) ou por seletor de arquivos; vídeo acima de 15 min ou 2 GB entra com aviso de que não há garantia no hardware mínimo (RNF-12). | P0 | RN-01, RN-13 | Dado uma pasta com 2 vídeos válidos e 1 arquivo de texto, quando o usuário a arrasta para a janela, então 2 itens entram na fila com estado `importado` e o arquivo de texto é listado como ignorado com o motivo; dado uma pasta com 1 vídeo e 1 imagem (JPG ou GIF animado), então só o vídeo entra na fila e a imagem é listada como ignorada com o motivo. | novo |
| RF-02 | Fila em lote persistente: cada item passa pelas etapas configuradas, com estado e progresso visíveis, e a fila sobrevive a fechar e reabrir o app. | P0 | RN-06, RN-11 | Dado 3 itens na fila com 1 em processamento, quando o app é fechado e reaberto, então os 3 itens aparecem com o mesmo estado e o job interrompido é retomado ou reiniciado sem intervenção. | novo |
| RF-03 | Transcrever o áudio do vídeo localmente (Whisper), com idioma detectado ou fixado nas configurações, gerando texto com marcação de tempo por segmento e por palavra. | P0 | RN-01, RN-02 | Dado um vídeo sintético com fala conhecida, quando a transcrição termina, então o item tem texto e segmentos com início e fim em segundos, e nenhuma requisição de rede é feita durante o job. | novo |
| RF-04 | Gerar por rede de destino, com o LLM e só a partir de texto, título, descrição, hashtags e palavras-chave/tags, respeitando os limites de cada rede. O provedor é configurável (Claude, OpenAI ou Gemini, por um adaptador com interface única) e a chave é do usuário. Idioma dos metadados: o da transcrição, salvo outro nas configurações. | P0 | RN-02, RN-04, RN-14 | Dado um item transcrito e YouTube e TikTok como destino, quando o job de metadados termina, então há um conjunto de metadados por rede dentro dos limites de RN-04, e o corpo enviado ao LLM contém só texto (verificado no teste de contrato). | novo |
| RF-05 | Revisar e editar os metadados e as publicações de um item antes de agendar; aprovar ou descartar. | P0 | RN-03, RN-04, RN-05 | Dado o modo revisão e um item com metadados gerados, quando o usuário edita o título e aprova, então a publicação é agendada com o título editado; sem aprovação, nada é agendado; dado a limpeza ligada e um item com derivados, quando o usuário o descarta, então os derivados são apagados e o vídeo bruto continua no lugar. | novo |
| RF-06 | Modo 100% automático, ligado nas configurações: o item segue da importação ao agendamento sem aprovação. | P0 | RN-03 | Dado o modo automático e uma conta YouTube conectada, quando um vídeo é importado, então ao fim do processamento há uma publicação agendada sem nenhuma ação do usuário. | novo |
| RF-07 | Conectar, listar e desconectar contas de cada rede por OAuth, usando os apps registrados pelo projeto em cada rede; retorno por loopback `127.0.0.1` com PKCE onde a rede aceitar, e pelo serviço de callback (RN-15) onde a rede exigir URL HTTPS ou segredo do app; tokens guardados no cofre do sistema e renovados automaticamente. | P0 | RN-08, RN-15 | Dado o fluxo OAuth simulado, quando o usuário conecta uma conta, então a conta aparece como conectada, o token está no cofre e não aparece no SQLite, nos logs nem em arquivos; dado a conexão da Meta com respostas gravadas, então o token guardado é o de longa duração, com a validade informada pela Meta. | novo |
| RF-08 | Publicar e agendar no YouTube (vídeo longo e Short) com upload retomável. | P0 | RN-04, RN-06, RN-07, RN-12 | Dado uma publicação agendada para o YouTube, quando chega o horário (ou, se houver agendamento nativo, no envio antecipado), então o adaptador faz o upload retomável e a publicação vai a `publicado` com o ID do vídeo; testado com respostas gravadas. | novo |
| RF-09 | Publicar e agendar Reels no Instagram. | P1 | RN-04, RN-06, RN-07, RN-12 | Dado uma publicação de Reels agendada, quando chega o horário, então o adaptador cria o contêiner, envia o vídeo, publica e registra o ID; testado com respostas gravadas. | novo |
| RF-10 | Publicar e agendar no TikTok. | P1 | RN-04, RN-06, RN-07, RN-12 | Dado uma publicação de TikTok agendada, quando chega o horário, então o adaptador inicia o envio, transfere o vídeo, consulta o estado até o fim e registra o resultado; testado com respostas gravadas. | novo |
| RF-11 | Calendário inteligente: sugerir data e hora de publicação por rede a partir de uma tabela de horários de pico editável, que já vem preenchida com valores de estudos públicos (cada valor com a fonte registrada) e pode ser restaurada ao padrão. | P1 | RN-09, RN-10, RN-16 | Dado a tabela de picos do Instagram com terça 19:00, quando um item é aprovado numa segunda às 20:00, então a sugestão é a próxima terça 19:00 no fuso do usuário. | novo |
| RF-12 | Regras de cross-posting: publicar nas redes escolhidas ao mesmo tempo ou com intervalo configurado entre elas, com metadados adaptados por rede. | P1 | RN-10 | Dado a regra "YouTube, depois Instagram 2 h depois, depois TikTok 4 h depois", quando o item é agendado para 10:00, então as publicações ficam em 10:00, 12:00 e 14:00, cada uma com os metadados da sua rede. | novo |
| RF-13 | Ver agendamentos em calendário (semana e mês) e em lista filtrável por rede e estado; reagendar e cancelar. | P1 | RN-09 | Dado uma publicação agendada, quando o usuário muda a data na visão de calendário, então a nova data é salva e aparece igual na lista. | novo |
| RF-14 | Log de status por publicação e por job: tentativas, horários, erros devolvidos pela rede e estado final, visível na interface. | P1 | RN-06 | Dado uma publicação que falhou por quota e depois foi publicada, quando o usuário abre o detalhe, então vê as duas tentativas com horário, erro da primeira e o ID da publicação. | novo |
| RF-15 | Publicação em segundo plano: o app fica na bandeja, inicia com o Windows (configurável, ligado por padrão) e publica no horário sem a janela aberta. | P0 | RN-07 | Dado a janela fechada e o app na bandeja, quando chega o horário de uma publicação, então ela é enviada e o ícone da bandeja indica o resultado. | novo |
| RF-16 | Notificação do sistema para publicação concluída, falha definitiva e publicação atrasada. | P1 | RN-06, RN-07 | Dado uma publicação que falhou definitivamente, quando a última tentativa termina, então uma notificação do Windows é exibida com o item e a rede. | novo |
| RF-17 | Legendas dinâmicas queimadas no vídeo a partir da transcrição, com destaque da palavra falada. | P1 | RN-01 | Dado um item transcrito, quando o job de legendas termina, então o derivado tem as legendas queimadas sincronizadas com os tempos por palavra (verificado por quadro extraído em tempo conhecido). | novo |
| RF-18 | Corte automático de silêncios com limiar de volume e duração mínima configuráveis. | P1 | — | Dado um vídeo sintético com 3 s de silêncio no meio e limiar padrão, quando o job de corte termina, então o derivado é ~3 s mais curto (tolerância de 0,3 s) e a transcrição dos derivados é reajustada aos novos tempos. | novo |
| RF-19 | Reenquadrar 16:9 para 9:16 acompanhando o rosto ou o assunto principal. | P1 | — | Dado um vídeo sintético 1920×1080 com um rosto que se move da esquerda para a direita, quando o job termina, então o derivado é 1080×1920 e o rosto fica dentro da faixa central em ≥ 90% dos quadros amostrados. | novo |
| RF-20 | Thumbnails: sugerir os melhores quadros e gerar capa com texto; enviar a capa à rede quando a API permitir. | P1 | RN-12 | Dado um item processado, quando o job de thumbnail termina, então há ao menos 3 quadros sugeridos e 1 capa com o título sobreposto, e o usuário pode escolher qual enviar. | novo |
| RF-21 | Limpeza automática dos arquivos após a confirmação de publicação em todas as redes agendadas, conforme a configuração. | P1 | RN-05 | Dado um item com publicações no YouTube e no TikTok e a limpeza ligada, quando só o YouTube confirma, então nenhum arquivo é apagado; quando o TikTok também confirma, então os derivados são apagados, o bruto continua no lugar (opção de bruto desligada) e o item fica com estado `concluído`; com a opção ligada, o bruto vai para a Lixeira do Windows. | novo |
| RF-22 | Configurações: pasta de trabalho, provedor e chave do LLM, modelo de transcrição (padrão `small`), idioma da transcrição e dos metadados, fuso horário, modo revisão/automático, limpeza (e a opção de mandar o bruto para a Lixeira), início com o Windows, tabela de picos, regras de cross-posting, etapas de edição ligadas. | P0 | RN-05, RN-08, RN-09 | Dado o usuário alterando o fuso e o modelo de transcrição, quando o app é reiniciado, então as escolhas continuam valendo; a chave do LLM fica no cofre, não no SQLite. | novo |
| RF-23 | Publicar e agendar no Facebook (Página). | P2 | RN-04, RN-06 | Dado uma publicação agendada no Facebook, quando chega o horário, então o adaptador publica e registra o ID; testado com respostas gravadas. | novo |
| RF-24 | Publicar e agendar no LinkedIn. | P2 | RN-04, RN-06 | Idem RF-23 para o LinkedIn. | novo |
| RF-25 | Publicar no Kwai, se a pesquisa da Fase 5 achar API oficial e documentada de publicação. Sem API, o requisito sai do escopo por `/especificar mudanca`. | P2 | RN-12, EF-Q09 | Dado a pesquisa concluída, quando há API oficial, então a decisão e a fonte estão registradas e uma mudança de requisito foi aberta para o adaptador; quando não há, a mudança tira o RF-25 do escopo. | novo |
| RF-26 | Painel de métricas básicas por publicação e por rede: visualizações, retenção e engajamento (curtidas, comentários, compartilhamentos), onde a API oferecer. | P2 | RN-12 | Dado publicações no YouTube com métricas nas respostas gravadas, quando o painel é aberto, então mostra visualizações e engajamento por publicação e o total por rede, com a data da última coleta. | novo |
| RF-28 | Sugerir ajustes na tabela de horários de pico a partir do desempenho das publicações do próprio canal (RF-26); o usuário aceita ou recusa cada sugestão. | P2 | RN-16 | Dado métricas gravadas em que publicações de quinta 18:00 no YouTube têm o dobro da média de visualizações em 48 h, quando o usuário abre a tabela de picos, então vê a sugestão de incluir quinta 18:00 com o motivo, e nada muda sem aceitar. | novo |
| RF-29 | Identidade visual: ícone do app (instalador, atalho, janela, barra de tarefas e bandeja) feito do símbolo do logo; logo completo na tela inicial e em "Sobre", na variante para fundo claro ou escuro conforme o tema; cores da marca nos tokens do tema (RN-17). Fontes: `docs/logo-youchannel-fundo-escuro.webp` e `docs/logo-youchannel-fundo-claro.webp` (1024×1024, transparentes). | P1 | RN-17 | Dado o build do app, quando o instalador e o app são gerados, então o `.ico` contém 16, 32, 48 e 256 px, a janela e a bandeja usam o ícone, e o símbolo continua reconhecível em 16 px (verificado por imagem de referência no teste); dado o tema escuro, quando a tela inicial abre, então mostra a variante para fundo escuro. | novo |
| RF-30 | Compromissos: criar, editar e cancelar compromissos com tipo (gravação, reunião, parceria, prazo, outro), título, início e fim (ou dia inteiro), local ou link, notas e lembrete opcional por notificação do Windows; exibidos no calendário do app (semana e mês) junto com as publicações, com filtro por tipo. | P2 | RN-09 | Dado um compromisso "Gravação" criado para quinta 14:00–16:00 com lembrete de 30 min, quando o usuário abre o calendário, então o compromisso aparece na quinta junto com as publicações e, às 13:30, uma notificação do Windows é exibida. | novo |
| RF-31 | Integração com o Google Agenda: conectar a conta Google com o escopo de agenda (mesmo fluxo OAuth do RF-07, tokens no cofre), criar na conta a agenda própria "YouChannel" e sincronizar com ela nas duas direções. O que sincroniza é configurável: compromissos e publicações (padrão), só compromissos ou só publicações. Intervalo de sincronização definido em F6-1-T01 conforme os limites da API (EF-Q34). | P2 | RN-08, RN-09, RN-19 | Dado a conta conectada e a sincronização de compromissos e publicações (respostas gravadas), quando o usuário cria um compromisso no app, então no ciclo seguinte ele existe na agenda "YouChannel"; quando um evento é criado nessa agenda no Google, então aparece como compromisso no app; quando o mesmo evento é editado nos dois lados, prevalece a edição mais recente; nenhum evento de outra agenda é lido ou alterado; quando um evento recorrente é criado nessa agenda no Google, então só a primeira ocorrência vira compromisso e o app mostra o aviso. | novo |
| RF-32 | Coleta de comentários do YouTube e do Instagram: job diário em segundo plano que busca, de forma incremental, os comentários e respostas de todos os vídeos do canal do YouTube conectado e dos vídeos (Reels) da conta profissional do Instagram conectada, inclusive os publicados fora do app (no Instagram, a listagem das mídias da conta depende de EF-Q42), e guarda localmente só texto, data, nº de curtidas (no Instagram, se a API devolver o campo; EF-Q42), ID do comentário, ID do vídeo e rede (RN-18). No Instagram, as respostas vêm pela expansão de campo `replies`. O TikTok fica fora: não há API oficial de leitura de comentários para o criador (EF-Q36). | P2 | RN-12, RN-18, RN-20 | (1) Dado respostas gravadas do YouTube com 3 vídeos e 10 comentários, 2 já coletados, quando o job roda, então só os 8 novos são gravados, nenhum campo de autor é persistido e uma segunda execução sem novidades não grava nada. (2) Dado respostas gravadas do Instagram com 2 vídeos, 4 comentários e 1 resposta, quando o job roda, então os 5 são gravados com a rede Instagram, a resposta aponta para o comentário pai e nenhum campo de autor (incluindo `username`) é persistido. | novo |
| RF-33 | Análise de comentários pelo LLM: classificar cada comentário em crítica, sugestão, pedido de tema, pergunta, elogio ou outro, e gerar (a) por vídeo: críticas e o que melhorar, sugestões, perguntas sem resposta; (b) do canal por período: temas sugeridos com nº de menções e exemplos, críticas recorrentes e o que melhorar. Contagens calculadas localmente a partir da classificação. Roda sob demanda ("Analisar agora") e semanalmente se ligado nas configurações (ligado por padrão), só quando há comentários novos desde a última análise. Usa o provedor de LLM configurado (RF-04). | P2 | RN-02, RN-18 | Dado comentários gravados de 2 vídeos em que 3 pedem o tema "edição no celular", quando a análise do canal roda com o LLM simulado, então o resultado lista "edição no celular" com 3 menções e exemplos, e o corpo enviado ao LLM tem só os textos, sem nome, ID, foto ou link do autor (teste de contrato); dado nenhum comentário novo, quando chega a análise semanal, então o LLM não é chamado. | novo |
| RF-34 | Aba "Comentários": visão do canal num período escolhido e visão por vídeo, com as seções Temas sugeridos, Críticas, Sugestões, O que melhorar e Perguntas; cada item com nº de menções e até 3 comentários de exemplo; data da última coleta e da última análise; botão "Analisar agora". | P2 | RN-18 | Dado uma análise gravada do canal e de 1 vídeo, quando o usuário abre a aba e escolhe o vídeo, então vê as cinco seções daquele vídeo com contagens, exemplos e a data da última análise. | novo |
| RF-27 | Retomar após falha ou reinício: jobs interrompidos voltam à fila e uploads retomáveis continuam de onde pararam. | P0 | RN-06, RN-11 | Dado um upload interrompido a 50% e o app reaberto, quando o job é retomado, então o envio continua da posição confirmada pela rede, sem reenviar do início. | novo |

## 7. Regras de negócio
| ID | Regra |
|---|---|
| RN-01 | O vídeo e o áudio nunca saem da máquina, exceto no upload final para a rede escolhida. Nada vai para armazenamento em nuvem. |
| RN-02 | Ao LLM vai só texto: transcrição, título original (nome do arquivo), idioma, rede de destino e instruções; na análise de comentários, o texto dos comentários sem dados do autor (RN-18). |
| RN-03 | No modo revisão, nenhuma publicação é agendada sem aprovação explícita. No modo automático, o agendamento segue as regras de calendário e cross-posting. |
| RN-04 | Metadados respeitam os limites de cada rede (tamanho de título, legenda, número de hashtags). Metadados fora do limite são ajustados antes do envio e o ajuste aparece na revisão. Valores por rede: EF-Q06. |
| RN-05 | Limpeza (ligada por padrão): depois da confirmação de publicação em todas as redes agendadas para o item, os derivados são apagados. O vídeo bruto só vai para a Lixeira do Windows se o usuário ligar essa opção (desligada por padrão); nunca é apagado em definitivo pelo app. Com a limpeza ligada, descartar um item também apaga os derivados dele; o vídeo bruto fica no lugar. |
| RN-06 | Falhas temporárias: até 5 tentativas com backoff exponencial de ~1, 2, 4, 8 e 16 min mais jitter de até 20%; depois, falha definitiva com notificação. Erro de quota não conta como tentativa: leva a `aguardando_quota` com nova tentativa agendada para a renovação da quota informada pela rede (ou 1 h, se a rede não informar). Nunca loop. |
| RN-07 | Publicação atrasada (PC desligado ou app fechado no horário, sem agendamento nativo na rede): ao voltar, se o atraso for ≤ 2 h, publica na hora e registra o atraso no log; se for > 2 h, não publica e notifica o usuário com as opções "Publicar agora" e "Remarcar para o próximo pico". Quando a rede tem agendamento nativo comprovado (EF-Q05/EF-Q08), o envio é feito antecipadamente e a regra não se aplica. |
| RN-08 | Tokens OAuth e chave do LLM só no cofre do sistema (Electron `safeStorage`); nunca no SQLite, em log ou em arquivo. O motor recebe o token por chamada e não o guarda. |
| RN-09 | Datas guardadas em UTC; exibidas e sugeridas no fuso configurado pelo usuário. |
| RN-10 | Cross-posting: o intervalo entre redes é ≥ 0 minuto; com intervalo 0 as publicações são simultâneas. |
| RN-11 | Uma publicação nunca é enviada duas vezes à mesma conta por causa de retentativa ou retomada: antes de reenviar, o adaptador consulta o estado na rede. |
| RN-12 | Só APIs oficiais e documentadas. Recurso sem API (agendamento nativo, capa, métrica) não é simulado por automação de navegador. |
| RN-13 | Formatos de entrada: arquivos de vídeo reconhecidos pelo FFmpeg, com ao menos uma faixa de vídeo. São ignorados, com motivo, os arquivos de texto, as imagens (JPG, PNG, WEBP, SVG, ICO, AVIF, HEIC, GIF e APNG, inclusive animados) e os áudios cuja única faixa de vídeo é a capa, mesmo quando o FFmpeg os lê como vídeo. |
| RN-14 | Metadados no idioma da transcrição, salvo idioma fixado nas configurações. |
| RN-15 | O serviço de callback OAuth (`services/oauth-callback/`, Cloudflare Workers) só troca o código de autorização por tokens e, quando a rede exige o segredo do app também na renovação (hoje só o TikTok, `POST /refresh/tiktok`), renova o token; na conexão da Meta, troca também, na mesma chamada, o token de curta duração pelo de longa duração, porque essa troca exige o segredo do app (F3-1-T05); usa o segredo do app e devolve os tokens ao app em `127.0.0.1` ou na resposta da renovação; não grava tokens, códigos nem dados do usuário, e não registra em log nada além de status HTTP e tempo. Nenhum vídeo passa por ele. |
| RN-17 | Cores da marca (amostradas das imagens do logo, aproximadas): gradiente rosa `#FF3265` → roxo `#822BFF`; texto escuro `#101B2E`; fundo escuro `#0B0F1A`. Mudança de cor ou de logo passa por `/especificar mudanca`. |
| RN-16 | Todo valor padrão da tabela de horários de pico tem fonte registrada (estudo público citado com link); valor sem fonte não entra no padrão. |
| RN-18 | Comentários são dados de terceiros: nem o app nem o LLM recebem ou guardam nome, ID de canal, foto ou link do autor; ao LLM vai só o texto. Comentários e análises ficam só no SQLite local. |
| RN-19 | Sincronização com o Google Agenda: o app só lê e grava a agenda "YouChannel" que ele criou; datas em UTC (RN-09); em conflito prevalece a edição mais recente; compromisso apagado num lado é apagado no outro. Evento de publicação: mudar o horário no Google reagenda a publicação se ela ainda não foi enviada; se já foi enviada ou está em envio, a mudança é desfeita e o usuário é notificado; apagar o evento no Google não cancela a publicação: o app recria o evento e pergunta "Cancelar a publicação?". Desconectar o Google não apaga eventos da agenda. Evento recorrente criado no Google entra só com a primeira ocorrência, e o app avisa que as demais não são importadas. |
| RN-20 | A coleta de comentários nunca disputa quota com as publicações: publicação tem prioridade na fila; ao primeiro erro de quota a coleta para e volta no ciclo seguinte, sem contar como falha (RN-06). |

## 8. Fluxos
### FL-01 — Do vídeo bruto à publicação (fluxo principal)
1. O usuário arrasta arquivos ou uma pasta (RF-01).
2. O motor cria um item por vídeo e enfileira os jobs (RF-02).
3. Transcrição local (RF-03).
4. Edição automática conforme as configurações: corte de silêncio, 9:16, legendas, thumbnails (RF-17 a RF-20).
5. Metadados por rede de destino (RF-04).
6. Modo revisão: o usuário revisa e aprova (RF-05). Modo automático: segue direto (RF-06).
7. O calendário sugere horários e as regras de cross-posting geram as publicações (RF-11, RF-12).
8. No horário, o adaptador da rede publica (RF-08 a RF-10, RF-15), registra o log (RF-14) e notifica (RF-16).
9. Com todas as redes confirmadas, a limpeza roda (RF-21).

**Alternativos e erros:** arquivo sem vídeo → ignorado com motivo (RN-13). Falha do LLM → job com nova tentativa (RN-06); o usuário pode escrever os metadados à mão na revisão. Conta desconectada ou token expirado sem renovação → publicação `requer_ação` e notificação. Quota → `aguardando_quota` (RN-06). PC desligado no horário → RN-07.

### FL-02 — Conectar conta (RF-07)
O usuário escolhe a rede, o app abre o navegador do sistema no consentimento da rede, recebe o retorno em `127.0.0.1` (YouTube, com PKCE) ou pelo serviço de callback (Meta e TikTok, RN-15; o TikTok também renova o token por ele), obtém os tokens, guarda no cofre e mostra a conta conectada. Erros: consentimento negado, escopo faltando, app da rede sem aprovação (restrições: EF-Q07, EF-Q08).

### FL-04 — Sincronizar com o Google Agenda (RF-30, RF-31)
O usuário conecta o Google Agenda (consentimento do escopo de agenda na conta Google), o app cria a agenda "YouChannel" e, a cada ciclo, envia as mudanças locais e busca as mudanças da agenda de forma incremental, aplicando RN-19. Erros: consentimento negado, agenda "YouChannel" apagada pelo usuário (o app pergunta se a recria), token revogado (estado `requer_ação` na tela Contas), quota (RN-06).

### FL-05 — Analisar comentários (RF-32 a RF-34)
1. O job diário coleta os comentários novos de todos os vídeos do canal (RF-32, RN-20).
2. Sob demanda ou na análise semanal (só com comentários novos), o motor envia ao LLM só os textos (RN-18) e recebe a classificação em JSON validado.
3. O motor calcula contagens e monta o resumo por vídeo e do canal; a aba "Comentários" mostra o resultado (RF-34).

**Erros:** falha do LLM → nova tentativa (RN-06), a última análise válida continua visível; canal sem comentários → aba com estado vazio explicado.

### FL-03 — Atualização do app
Ao abrir e a cada 6 h com o app aberto, o app consulta o GitHub Releases; havendo versão nova, baixa em segundo plano e instala ao fechar, com aviso. Antes da primeira abertura da versão nova com migração, o SQLite é copiado (RP-04).

## 9. Requisitos não funcionais
| ID | Categoria | Requisito com número |
|---|---|---|
| RNF-01 | Compatibilidade | Windows 10 e 11, 64 bits. Hardware mínimo: CPU de 4 núcleos, 8 GB de RAM, 10 GB livres em disco, sem GPU obrigatória; GPU NVIDIA usada para transcrição se existir. |
| RNF-02 | Desempenho | Interface responde a cliques em ≤ 200 ms com até 500 itens na fila e 1.000 publicações no histórico. |
| RNF-03 | Desempenho | Motor responde ao health check em ≤ 15 s após o app abrir. |
| RNF-04 | Desempenho | Meta: transcrição com faster-whisper `small` em CPU no hardware mínimo em ≤ 1× a duração do vídeo. Medida na Fase 2 (F2-2-T03); se não for atingível, a meta muda por `/especificar mudanca`. |
| RNF-05 | Desempenho | Nenhum processamento pesado no processo main nem no renderer; a interface não trava durante transcrição ou renderização. |
| RNF-06 | Segurança | API do motor só em `127.0.0.1`, com token de sessão; sem token, 401. Electron com `contextIsolation`, `sandbox` e sem `nodeIntegration`. |
| RNF-07 | Privacidade/LGPD | Nenhum dado do usuário enviado a terceiros além do upload final às redes, do texto ao LLM (incluindo textos de comentários sem autor, RN-18), do código de autorização ao serviço de callback (RN-15) e dos compromissos e publicações à agenda "YouChannel" do próprio usuário no Google (RF-31). Sem telemetria. |
| RNF-08 | Disponibilidade | Publicação no horário com o app na bandeja: atraso ≤ 2 min em relação ao agendado, com o PC ligado e rede disponível. |
| RNF-09 | Confiabilidade | Nenhum job perdido em encerramento abrupto: após reabrir, 100% dos jobs não concluídos voltam à fila. |
| RNF-10 | Manutenibilidade | Cobertura de testes ≥ 80% em `app/` e em `engine/`. |
| RNF-11 | Usabilidade | Textos da interface em português do Brasil, centralizados. |
| RNF-12 | Capacidade | Vídeos de entrada de até 15 min e 2 GB processados no hardware mínimo sem falta de memória (meta medida em F2-4-T07). |

## 10. Dados
| Entidade | Atributos principais | Relações |
|---|---|---|
| Item (video) | id, caminho do bruto, hash, duração, resolução, estado, criado_em | 1:N transcrição, derivados, publicações, jobs |
| Transcrição | idioma, texto, segmentos (início, fim, texto, palavras) | N:1 item |
| Derivado | tipo (corte, 9:16, legendado, thumbnail, capa), caminho, parâmetros | N:1 item |
| Metadados | rede, título, descrição, hashtags, tags, ajustado (sim/não) | N:1 item |
| Conta | rede, nome exibido, id externo, estado (o token fica no cofre) | 1:N publicações |
| Publicação | rede, conta, derivado, metadados, agendado_para (UTC), estado, id externo, url | N:1 item; 1:N tentativas |
| Tentativa (log) | início, fim, resultado, código e mensagem de erro | N:1 publicação |
| Job | tipo, estado, progresso, tentativas, próximo_em, erro | N:1 item |
| Configuração | chave, valor | — |
| Horário de pico | rede, dia da semana, hora | — |
| Regra de cross-posting | redes em ordem, intervalo | — |
| Métrica | publicação, coletada_em, visualizações, curtidas, comentários, compartilhamentos, retenção | N:1 publicação |
| Compromisso | tipo, título, início e fim (UTC) ou dia inteiro, local/link, notas, lembrete, atualizado_em | 0:1 vínculo de agenda |
| Vínculo de agenda | compromisso ou publicação, id do evento no Google, versão/etag remota, sincronizado_em | 1:1 compromisso ou publicação |
| Comentário | rede, id externo do comentário, id externo do vídeo, publicação (se do app), id do pai (resposta), texto, publicado_em, curtidas, coletado_em (sem dados do autor, RN-18) | N:1 vídeo do canal; 1:N classificação |
| Análise de comentários | escopo (vídeo ou canal + período), provedor do LLM, gerada_em, categorias por comentário, resumo (temas, críticas, sugestões, o que melhorar, perguntas) | N:1 vídeo do canal ou canal |

**Retenção e descarte.** Banco SQLite local por instalação. Derivados ficam na pasta de trabalho até a limpeza (RN-05). Logs locais com rotação (RP-05). Desinstalar não apaga a pasta de trabalho nem o banco sem perguntar.

## 11. Integrações externas
| Sistema | Direção | Formato | Autenticação | Se falhar | Fonte (doc oficial) |
|---|---|---|---|---|---|
| YouTube Data API v3 | saída (upload, agendamento, capa); entrada (estado, métricas, comentários) | REST JSON + upload retomável | OAuth 2.0 (app instalado, loopback + PKCE) | RN-06; coleta de comentários: RN-20 | https://developers.google.com/youtube/v3/docs/videos/insert ; https://developers.google.com/identity/protocols/oauth2/native-app ; comentários: EF-Q35 |
| Google Calendar API | ida e volta (agenda "YouChannel", eventos) | REST JSON | OAuth 2.0 da conta Google (mesmo app do projeto, escopo de agenda) | RN-06; sincronização retoma no ciclo seguinte | EF-Q34 |
| Instagram (Graph API, Content Publishing) | saída (Reels); entrada (estado, métricas, comentários) | REST JSON + upload retomável | OAuth da Meta (comentários: `instagram_manage_comments`) | RN-06; coleta de comentários: RN-20 | https://developers.facebook.com/docs/instagram-platform/content-publishing ; comentários: https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-media/comments |
| TikTok Content Posting API | saída (vídeo); entrada (estado) | REST JSON + upload em partes | OAuth TikTok (Login Kit desktop, PKCE) | RN-06 | https://developers.tiktok.com/doc/content-posting-api-reference-direct-post ; https://developers.tiktok.com/doc/login-kit-desktop |
| Serviço de callback OAuth (Cloudflare Workers, do projeto) | ida e volta (código → tokens; renovação do token do TikTok) | HTTPS JSON | segredo do app como variável do Worker | conexão falha com mensagem; nada a refazer | https://developers.cloudflare.com/workers/ |
| Facebook (Páginas) | saída | REST JSON | OAuth da Meta | RN-06 | EF-Q15 |
| LinkedIn | saída | REST JSON | OAuth LinkedIn | RN-06 | EF-Q15 |
| Kwai | — | — | — | — | EF-Q09 |
| Provedores do LLM: Anthropic, OpenAI, Google Gemini | saída (texto) / entrada (JSON) | REST JSON | chave de API do usuário (cofre) | RN-06; metadados manuais na revisão | https://docs.anthropic.com ; https://platform.openai.com/docs ; https://ai.google.dev/gemini-api/docs |
| GitHub Releases | entrada (atualizações) | electron-updater (`latest.yml`) | pública | app segue na versão atual | https://www.electron.build/auto-update |

## 12. Telas e relatórios
| Tela | Conteúdo e validações |
|---|---|
| Importar (início) | Área de arrastar e soltar, botão de seletor, lista dos arquivos ignorados com motivo. |
| Fila | Itens com miniatura, estado, etapa e progresso; ações: pausar, cancelar, repetir. |
| Revisão do item | Player do derivado, transcrição, metadados por rede (contador de caracteres contra RN-04), thumbnails para escolha, publicações sugeridas; aprovar/descartar. |
| Calendário | Semana e mês, com publicações e compromissos (filtro por tipo); arrastar para reagendar; criar compromisso clicando num horário. |
| Compromisso | Formulário de RF-30 (tipo, título, início/fim ou dia inteiro, local/link, notas, lembrete); fim depois do início. |
| Comentários | Visão do canal por período e por vídeo; seções de RF-34; "Analisar agora"; data da última coleta e análise; estado vazio explicado. |
| Lista de publicações | Filtros por rede, estado e período; detalhe com log de tentativas. |
| Contas | Redes, contas conectadas, conectar/desconectar, estado do token; Google Agenda (conectar, o que sincronizar, último ciclo). |
| Métricas | Por publicação e por rede, data da última coleta. |
| Configurações | Itens de RF-22, sincronização do Google Agenda (RF-31) e análise semanal de comentários (RF-33), com validação (chave do LLM testada antes de salvar; pasta de trabalho gravável). |

## 13. Requisitos de produção
| ID | Requisito |
|---|---|
| RP-01 | Distribuição por instalador NSIS `.exe` (Windows x64, electron-builder) publicado no GitHub Releases pelo CI (runner Windows) ao criar tag `v*`. |
| RP-02 | Auto-update com electron-updater (provider `github`), verificação ao abrir e a cada 6 h. |
| RP-03 | O motor Python vai dentro do instalador empacotado com PyInstaller no modo `onedir`, com o FFmpeg ao lado (baixado no build, fora do git); o app inicia e encerra o motor e mostra erro claro se o motor não responder em 15 s. |
| RP-04 | Antes de aplicar migração Alembic, o app copia o SQLite para `backups/` com data e versão, mantendo os 5 últimos; falha na migração restaura a cópia. Toda migração tem `downgrade`. |
| RP-05 | Logs locais do app e do motor em `%APPDATA%/YouChannel/logs`, com rotação de 10 MB × 5 arquivos, sem tokens nem chaves; botão "Abrir pasta de logs". |
| RP-06 | Health check `GET /api/v1/health` usado pelo app e pelo smoke test do CI. |
| RP-07 | Toda fase termina com instalador gerado e smoke test (instalar em silêncio, abrir, health check 200, fechar) no runner Windows; a Fase 1 publica uma release rascunho. |
| RP-08 | Critério para publicar release: CI verde (lint, testes com cobertura ≥ 80%, build, smoke); CHANGELOG atualizado; confirmação do usuário no `/implantar`. |
| RP-09 | Plano de volta: despublicar a release (voltar a rascunho) e publicar versão de correção. |
| RP-10 | v1 sem assinatura de código: o instalador mostra aviso do SmartScreen e antivírus pode acusar falso positivo no motor; as notas da release e o README explicam como prosseguir. |
| RP-11 | O serviço de callback OAuth é publicado pelo CI (Cloudflare Workers) com os segredos dos apps como secrets do repositório/Worker; nunca no código nem no instalador. |

## 14. Premissas, restrições e riscos
- Um desenvolvedor; desenvolvimento na nuvem Linux, build Windows só no CI.
- O projeto registra um app por rede (Google, Meta, TikTok) e passa pelas verificações/auditorias de cada plataforma; isso depende das plataformas e não tem prazo garantido.
- Publicação antes das auditorias (fontes em `docs/INTEGRACOES.md`): no YouTube, a restrição a privado para projeto de API não verificado foi revogada em 02/11/2026 (histórico de revisões da API: "no longer restricted to private viewing mode"); no TikTok, cliente não auditado só publica com visibilidade `SELF_ONLY` e no máximo 5 contas por 24 h (Content Sharing Guidelines). Até a auditoria do TikTok, a publicação real nele fica só privada.
- Homologação por canal de teste: antes da release pública, uma pré-release (`-beta.N`) no GitHub Releases passa pelo smoke test; além disso, há smoke test em toda fase.
- Um serviço externo do projeto (callback OAuth) passa a existir; ele não guarda dados (RN-15) e é a única exceção ao "sem servidor".
- O escopo de agenda entra no mesmo app Google do YouTube e pode ampliar a verificação OAuth do Google (EF-Q34); a leitura de comentários pode pedir escopo diferente do upload (EF-Q35). No Instagram, a leitura de comentários pede a permissão `instagram_manage_comments`: quem já conectou a conta precisa autorizar de novo, e a permissão pode exigir revisão do app pela Meta (EF-Q43).
- Riscos detalhados: seção 14 do plano.

## 15. Questões em aberto
Decididas com o usuário em 2026-12-15 (registro também em "Decisões tomadas" do plano):
| ID | Pergunta | Decisão |
|---|---|---|
| EF-Q01 | Quem registra os apps nas redes e como o OAuth volta ao app? | Apps do projeto; loopback + PKCE onde a rede aceitar; serviço HTTPS mínimo de callback onde exigir. |
| EF-Q02 | Provedor do LLM e chave. | Chave do usuário; provedor configurável (Claude, OpenAI, Gemini) por adaptador. |
| EF-Q03 | Hardware mínimo e modelo padrão. | CPU 4 núcleos, 8 GB, 10 GB livres, sem GPU obrigatória; faster-whisper `small`; GPU NVIDIA se houver. |
| EF-Q04 | Publicação atrasada. | Publica se atraso ≤ 2 h; senão notifica com "Publicar agora" / "Remarcar para o próximo pico". |
| EF-Q09 | Kwai. | Tarefa de pesquisa na Fase 5 (sem código); resultado decide por `/especificar mudanca`. |
| EF-Q10 | Fila persistida. | Fila própria em tabela do SQLite (SQLAlchemy + Alembic). |
| EF-Q11 | O que a limpeza apaga. | Só derivados; bruto para a Lixeira só se o usuário ligar (desligado por padrão). |
| EF-Q12 | Empacotamento do motor. | PyInstaller `onedir`. |
| EF-Q13 | Assinatura de código. | Sem certificado na v1. |
| EF-Q14 | Tentativas. | 5, backoff ~1–16 min com jitter; quota não conta tentativa. |
| EF-Q16 | Onde hospedar o callback OAuth. | Cloudflare Workers, em `services/oauth-callback/`. |
| EF-Q17 | Origem dos horários de pico. | Padrões de estudos públicos com fonte; depois, sugestões a partir das métricas do canal (RF-28). |
| EF-Q20 | Metas de desempenho. | Aceitas: UI ≤ 200 ms, motor ≤ 15 s, atraso ≤ 2 min, transcrição ≤ 1× (medida). |
| EF-Q22 | Onde o logo aparece e como registrar. | Mudança na EF (v1.1) + tarefa na Fase 1. |
| EF-Q23 | Fonte dos ícones. | Imagens transparentes enviadas pelo usuário (fundo claro e escuro). |
| EF-Q21 | Maior vídeo de entrada. | Até 15 min e 2 GB no hardware mínimo; acima disso, o app aceita mas avisa que não há garantia. |
| EF-Q24 | O que o agendador gerencia junto com o Google Agenda? | Compromissos e publicações; nas configurações dá para escolher só compromissos ou só publicações. |
| EF-Q25 | Direção da sincronização. | Bidirecional; em conflito vale a edição mais recente. |
| EF-Q26 | De quais redes vêm os comentários? | YouTube primeiro; Instagram e TikTok depois da verificação da doc (EF-Q36). |
| EF-Q27 | O que dos comentários vai ao LLM? | Só o texto, sem dados do autor (RN-18). |
| EF-Q28 | Em que fase entram agenda e comentários? | Nova Fase 6, depois da Fase 5. |
| EF-Q29 | Em qual agenda do Google gravar? | Agenda própria "YouChannel" criada pelo app. |
| EF-Q30 | Quando coletar e analisar? | Coleta diária; análise sob demanda e semanal (só com comentários novos). |
| EF-Q31 | Análise por vídeo ou do canal? | As duas. |
| EF-Q32 | Evento de publicação alterado no Google. | Mover reagenda (se ainda não enviada); apagar não cancela: o app recria e pergunta. |
| EF-Q33 | Quais vídeos analisar? | Todos os vídeos do canal, inclusive os publicados fora do app. |

Resolvidas pelas tarefas de verificação (F2-3-T01 e F3-1-T01, fontes e trechos em `docs/INTEGRACOES.md`) e registradas na v1.3 em 2026-12-16:
| ID | Pergunta | Resultado |
|---|---|---|
| EF-Q05 | Agendamento nativo no Instagram e no TikTok? | Não encontrado em nenhuma das duas: as duas redes seguem a RN-07 (despacho pelo app na bandeja, tolerância de 2 h). |
| EF-Q06 | Limites de metadados por rede. | YouTube: título 100, descrição 5.000, tags 500 caracteres no total. Instagram: legenda 2.200 caracteres, 30 hashtags, 20 menções, sem título. TikTok: legenda 2.200 UTF-16 runes. Quantidade de hashtags no YouTube e no TikTok sem fonte: EF-Q38. |
| EF-Q07 | Cliente não auditado no TikTok e segredo na troca do código. | Só `SELF_ONLY` e até 5 contas por 24 h; a troca exige `client_secret`, então o TikTok usa o callback (RN-15). |
| EF-Q08 | YouTube: restrição a privado, `publishAt`, quota de upload, thumbnail. | Restrição a privado revogada em 02/11/2026; `status.publishAt` só com `privacyStatus` `private`; `videos.insert` com bucket próprio de 100 uploads por dia; `thumbnails.set` aceita JPEG/PNG até 50 MiB, também em Shorts; custo de quota da capa sem fonte: EF-Q40. OAuth de app instalado: loopback `127.0.0.1` + PKCE. |
| EF-Q19 | Instagram: arquivo local sem URL pública; redirect só HTTPS? | Upload retomável por arquivo local (`rupload.facebook.com`); `file_url` descartado por violar RN-01. Regra explícita de redirect só HTTPS não encontrada; o callback em HTTPS atende de qualquer forma. |
| EF-Q41 | O PR #47 (F3-1-T04) pôs a renovação do token do TikTok no Worker, mas a RN-15 dizia "só troca o código". Como resolver? | Mudança v1.4: a RN-15 passa a permitir a renovação quando a rede exige o segredo do app nela (TikTok: "Each request includes your client secret", `docs/INTEGRACOES.md`), sem gravar nada (escolha do usuário, 2026-12-16). |
| EF-Q37 | A seção 15 listava como pendentes questões já resolvidas pelas verificações. Como corrigir? | Mudança v1.3 que só registra os resultados, sem alterar requisito (escolha do usuário, 2026-12-16). |
| EF-Q35 | YouTube: escopo e quota para listar comentários de todos os vídeos do canal; paginação e só os novos. | Escopo `youtube.force-ssl`; `commentThreads.list` custa 1 unidade por página; `allThreadsRelatedToChannelId` cobre todos os vídeos do canal; sem filtro de data: buscar com `order=time` e parar no primeiro comentário já guardado (F6-2-T01, registrado na v1.5). |
| EF-Q36 | Instagram e TikTok têm API oficial para ler os comentários dos próprios vídeos? | Instagram: sim, `GET /<IG_MEDIA_ID>/comments` com `instagram_basic` e `instagram_manage_comments` (login pelo Facebook), token do criador da mídia, respostas por expansão de campo, até 50 por consulta, sem filtro de data; entra na coleta pela v1.5. TikTok: só a Research API, para pesquisadores aprovados; fica fora (F6-2-T01). |

Pendentes (cada uma tem tarefa de verificação que a resolve antes de usar o dado):
| ID | Pergunta | Opções | Recomendada | Dono | Prazo |
|---|---|---|---|---|---|
| EF-Q38 | Quantidade máxima de hashtags por publicação no YouTube e no TikTok (RN-04). Não encontrada nas páginas lidas em F2-3-T01 e F3-1-T01. | Valor com fonte oficial; sem fonte | Sem fonte, a rede fica sem ajuste de quantidade de hashtags (regra de EF-Q06); nenhum número sem fonte | F3-2-T02 (TikTok), F4-T05 (YouTube) | antes de F3-3-T07 (TikTok) e F4-T07 (YouTube) |
| EF-Q39 | Instagram: teto de publicações por 24 h, já que a mesma página cita 100 e 50 (RN-06). | Consultar `content_publishing_limit` antes de publicar; teto fixo de 50; teto fixo de 100 | Consultar `content_publishing_limit` e, se a consulta falhar, usar o menor (50) | F3-2-T01 (pergunta pela caixa de perguntas se o conflito persistir) | antes de F3-2-T01 |
| EF-Q40 | Custo de quota de `thumbnails.set` no YouTube (RF-20). Não encontrado em F2-3-T01. | — | Registrar o que a doc diz | F4-T05 | antes de F4-T05 |
| EF-Q15 | APIs oficiais de publicação de vídeo em Páginas do Facebook e no LinkedIn, escopos e aprovação exigida. Fontes: https://developers.facebook.com/docs/video-api ; https://learn.microsoft.com/linkedin/ | — | Registrar o que a doc diz | F5-T01 | antes de F5-T03 |
| EF-Q18 | Biblioteca de detecção/rastreamento de rosto para o 9:16 (RF-19). | MediaPipe Face Detection; OpenCV (DNN/Haar) | MediaPipe (detecção pronta, roda em CPU) | Usuário, perguntado em F4-T02 | antes de F4-T02 |
| EF-Q34 | Google Calendar API: escopo OAuth mínimo que permita criar e gerenciar só a agenda do app; sincronização incremental (token de sincronização) e o que fazer quando ele expira; limites de uso que definem o intervalo do ciclo; efeito do escopo na verificação do app Google. Fonte a conferir: https://developers.google.com/calendar/api/guides/sync e a página de escopos da Calendar API | Escopo restrito à agenda criada pelo app; escopo geral de agenda | Menor escopo que a doc permitir | F6-1-T01 | antes de F6-1-T05 |
| EF-Q42 | Instagram: como listar as mídias (vídeos/Reels) da conta profissional, inclusive as publicadas fora do app; paginação de `/<IG_MEDIA_ID>/comments`; se o comentário traz o nº de curtidas. Não conferidos em F6-2-T01. | — | Registrar o que a doc diz | F6-2-T02b | antes de F6-2-T02b |
| EF-Q43 | Instagram: a permissão `instagram_manage_comments` exige revisão do app (acesso avançado) para a conta do próprio dono? Qual o limite de requisições da leitura de comentários? Não confirmados em F6-2-T01. | — | Registrar o que a doc diz; se exigir revisão, incluir no checklist `docs/APROVACOES-REDES.md` | F6-2-T02b | antes de F6-2-T02b |
| EF-Q44 | Meta: qual a validade do token de longa duração no fluxo usado (Facebook Login for Business), como ele é renovado e se a renovação exige novo consentimento? Não conferido na documentação oficial. | — | Registrar o que a doc diz em `docs/INTEGRACOES.md`; se contradisser a RN-15, voltar a `/especificar mudanca` | F3-1-T05 | antes de codificar F3-1-T05 |

Toda tarefa de verificação registra a fonte e o trecho em `docs/INTEGRACOES.md`. Se a fonte contradisser a EF, a tarefa para e pede `/especificar mudanca`.

## 16. Rastreabilidade
| Requisito | Fase/Subfase | Tarefas |
|---|---|---|
| RF-01 | 2-1, 2-4 | F2-1-T03, F2-2-T01, F2-4-T01 |
| RF-02 | 2-1, 2-4 | F2-1-T02, F2-1-T03, F2-4-T02 |
| RF-03 | 2-2 | F2-2-T02, F2-2-T03 |
| RF-04 | 2-2 | F2-2-T04, F2-2-T05, F2-2-T06 |
| RF-05 | 2-4 | F2-4-T03 |
| RF-06 | 2-4 | F2-4-T04 |
| RF-07 | 2-3, 2-4, 3-1 | F2-3-T02, F2-4-T05, F3-1-T02, F3-1-T03, F3-1-T04, F3-1-T05 |
| RF-08 | 2-3 | F2-3-T01, F2-3-T03 |
| RF-09 | 3-1, 3-2 | F3-1-T01, F3-2-T01 |
| RF-10 | 3-1, 3-2 | F3-1-T01, F3-2-T02 |
| RF-11 | 3-3 | F3-3-T01 |
| RF-12 | 3-3 | F3-3-T02 |
| RF-13 | 3-3 | F3-3-T03 |
| RF-14 | 3-3 | F3-3-T04 |
| RF-15 | 2-3, 2-4 | F2-3-T04, F2-4-T06 |
| RF-16 | 3-3 | F3-3-T05 |
| RF-17 | 4 | F4-T03 |
| RF-18 | 4 | F4-T01 |
| RF-19 | 4 | F4-T02 |
| RF-20 | 4 | F4-T04, F4-T05 |
| RF-21 | 3-3 | F3-3-T06 |
| RF-22 | 2-4, 4 | F2-4-T04, F4-T06 |
| RF-23 | 5 | F5-T01, F5-T03 |
| RF-24 | 5 | F5-T01, F5-T04 |
| RF-25 | 5 | F5-T02 |
| RF-26 | 5 | F5-T05, F5-T06 |
| RF-27 | 2-1, 2-3 | F2-1-T02, F2-3-T03 |
| RF-29, RN-17 | 1-1 | F1-1-T06 |
| RF-28 | 5 | F5-T07 |
| RF-30 | 6-1 | F6-1-T02, F6-1-T03, F6-1-T04 |
| RF-31 | 6-1 | F6-1-T01, F6-1-T02, F6-1-T05, F6-1-T06 |
| RF-32 | 6-2 | F6-2-T01, F6-2-T02, F6-2-T02b |
| RF-33 | 6-2 | F6-2-T03 |
| RF-34 | 6-2 | F6-2-T04 |
| RN-18 | 6-2 | F6-2-T02, F6-2-T02b, F6-2-T03 |
| RN-19 | 6-1 | F6-1-T06 |
| RN-20 | 6-2 | F6-2-T02, F6-2-T02b |
| RN-01, RN-02 | 2-2, 2-4, 6-2 | F2-2-T02, F2-2-T04, F2-4-T07, F6-2-T03 |
| RN-03 | 2-4 | F2-4-T03, F2-4-T04 |
| RN-04 | 2-2 | F2-2-T05 |
| RN-05 | 3-3 | F3-3-T06 |
| RN-06 | 2-1 | F2-1-T02 |
| RN-07 | 2-3 | F2-3-T04 |
| RN-08 | 2-3, 2-4 | F2-3-T02, F2-4-T04 |
| RN-09 | 2-1, 3-3 | F2-1-T01, F3-3-T01 |
| RN-10 | 3-3 | F3-3-T02 |
| RN-11 | 2-3, 3-2 | F2-3-T03, F3-2-T01, F3-2-T02 |
| RN-12 | todas as integrações | F2-3-T01, F3-1-T01, F5-T01, F5-T02, F6-1-T01, F6-2-T01 |
| RN-13 | 2-2 | F2-2-T01 |
| RN-14 | 2-2 | F2-2-T04 |
| RN-15 | 3-1 | F3-1-T02, F3-1-T04, F3-1-T05 |
| RN-16 | 3-3 | F3-3-T01 |
| RNF-01, RNF-12 | 1-3, 2-4 | F1-3-T01, F2-4-T07 |
| RNF-02, RNF-05, RNF-08 | 2-4 | F2-4-T07 |
| RNF-03 | 1-2 | F1-2-T01 |
| RNF-04 | 2-2 | F2-2-T03 |
| RNF-06 | 1-1, 1-2 | F1-1-T02, F1-1-T03, F1-2-T01 |
| RNF-07 | 2-2, 3-1, 6-1, 6-2 | F2-2-T04, F3-1-T02, F6-1-T06, F6-2-T03 |
| RNF-09 | 2-1 | F2-1-T02 |
| RNF-10 | 1-1 | F1-1-T04 |
| RNF-11 | 1-1 | F1-1-T03 |
| RP-01, RP-07, RP-08 | 1-3 | F1-3-T02, F1-3-T04 |
| RP-02 | 1-3 | F1-3-T03 |
| RP-03 | 1-2, 1-3 | F1-2-T01, F1-3-T01 |
| RP-04 | 1-2 | F1-2-T02 |
| RP-05 | 1-2 | F1-2-T03 |
| RP-06 | 1-1 | F1-1-T02 |
| RP-09, RP-10 | 1-3, FP | F1-3-T04, FP-T04 |
| RP-11 | 3-1 | F3-1-T02 |
| fundação | 1-1, 1-3 | F1-1-T01, F1-1-T05, F1-3-T05 |

## 17. Controle de mudanças e aprovação
| Versão | Data | O que mudou | Motivo | Impacto | Aprovado por |
|---|---|---|---|---|---|
| 0.1 | 2026-12-15 | Rascunho inicial | `/especificar` | — | — |
| 0.9 | 2026-12-15 | Decisões EF-Q01 a Q04, Q09 a Q14, Q16, Q17, Q20 e Q21; fases e rastreabilidade | Entrevista da especificação | Todos os requisitos | — |
| 1.0 | 2026-12-15 | EF aprovada com o plano de fases | Aprovação (F0-T04) | Plano passa a valer; `/executar-plano` liberado | JHerodek |
| 1.1 | 2026-12-15 | Novo RF-29 (identidade visual) e RN-17 (cores da marca); imagens do logo em `docs/` | Usuário enviou o logo (EF-Q22, EF-Q23) | Nova tarefa F1-1-T06; F1-3-T02 e F2-4-T06 dependem dela | JHerodek |
| 1.2 | 2026-12-15 | Novos RF-30 a RF-34 (compromissos, Google Agenda bidirecional, coleta e análise de comentários, aba Comentários), RN-18 a RN-20; RN-02 e RNF-07 ampliados; ator Google Agenda; FL-04 e FL-05; entidades, integração e telas novas; EF-Q24 a EF-Q33 decididas, EF-Q34 a EF-Q36 pendentes | Pedido do usuário: agendador integrado ao Google Agenda e aba de análise de críticas e sugestões dos comentários | Nova Fase 6 (subfases 6-1 e 6-2); Correção, Validação e Produção passam a 7, 8 e 9; FC-T00 depende de F6-2-T05; F1-3-T05 inclui o escopo de agenda; nenhuma tarefa entregue ou concluída é afetada | JHerodek |
| 1.3 | 2026-12-16 | Seção 15: EF-Q05, EF-Q06, EF-Q07, EF-Q08 e EF-Q19 passam a resolvidas, com o resultado das verificações; novas pendentes EF-Q38 (hashtags YouTube/TikTok), EF-Q39 (teto do Instagram) e EF-Q40 (quota da capa); EF-Q37 decidida. Seção 14: risco de publicação privada atualizado (YouTube revogado em 02/11/2026; TikTok confirmado) | A seção 15 listava como pendentes questões já resolvidas por F2-3-T01 e F3-1-T01 (EF-Q37) | Nenhum requisito ou regra muda; F3-2-T01, F3-2-T02 e F4-T05 ganham a verificação de EF-Q38 a EF-Q40; nenhuma tarefa entregue ou concluída é afetada | JHerodek |
| 1.4 | 2026-12-16 | RN-15 permite ao callback renovar o token quando a rede exige o segredo do app na renovação (TikTok); FL-02 e seção 11 corrigidas (TikTok vai pelo callback, não pelo loopback); rastreabilidade de RN-15 inclui F3-1-T04; EF-Q41 decidida | O PR #47 (F3-1-T04) foi mergeado com a renovação do TikTok no Worker, divergindo da RN-15; o TikTok exige o `client_secret` em toda chamada de token | Nenhuma tarefa nova: o código da `main` já cumpre a nova RN-15 (testes `rn15_*` do Worker cobrem a rota de renovação); F3-1-T04 continua concluída | JHerodek |
| 1.5 | 2026-12-17 | RF-32 inclui o Instagram (comentários e respostas dos vídeos da conta profissional, sem dados do autor); TikTok fica fora; EF-Q35 e EF-Q36 resolvidas; novas pendentes EF-Q42 e EF-Q43; integração do Instagram e riscos atualizados | F6-2-T01 confirmou API oficial de leitura de comentários no Instagram e nenhuma para o criador no TikTok (fontes em `docs/INTEGRACOES.md`) | Nova tarefa F6-2-T02b (coleta do Instagram e permissão `instagram_manage_comments` no OAuth da Meta); F6-2-T05 depende dela e simula o Instagram; F3-1-T03 (concluída) não é reaberta: a permissão nova entra pela F6-2-T02b | JHerodek |
| 1.6 | 2026-12-22 | RN-13 e RF-01: texto, imagem (inclusive GIF e APNG animados) e áudio com capa são recusados na importação; RN-05 e RF-05: descartar um item apaga os derivados, com a limpeza ligada; RN-19 e RF-31: evento recorrente do Google entra só com a primeira ocorrência, com aviso; RN-15 e RF-07: o callback troca o token de curta duração da Meta pelo de longa duração; nova pendente EF-Q44 | Decisões do usuário na fase de correção (R16 a R18) que a EF ainda não descrevia; o Worker entrega hoje o token de curta duração da Meta | RN-13, RN-05 e RN-19: nenhuma tarefa nova, o código da `main` já cumpre (PRs #317, #327 e #324). RN-15: nova tarefa F3-1-T05, pendente; F3-1-T02 e F3-1-T03 (concluídas) não são reabertas | JHerodek |
| 1.7 | 2026-12-23 | Seção 14: "Sem homologação" vira homologação por canal de teste (pré-release) | Decisão do canal de teste no `/implantar` | FP-T04; sem mudança de código | JHerodek (caixa, FP-T01) |
