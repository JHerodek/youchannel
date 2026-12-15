# Especificação Funcional — YouChannel

## 1. Identificação
| Projeto | Versão | Data | Autor | Aprovador | Status |
|---|---|---|---|---|---|
| YouChannel | 1.1 | 2026-12-15 | Claude Code (`/especificar`) | JHerodek (usuário, pela caixa de perguntas) | Aprovada |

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
- **Fora (explícito):** macOS e Linux; versão web; armazenamento em nuvem; multiusuário e equipes; automação de navegador ou endpoints não documentados das redes; envio de vídeo ou áudio ao LLM.

## 4. Atores e perfis de acesso
| Ator | Descrição |
|---|---|
| Usuário | Única pessoa que usa a instalação. Acesso total ao app. |
| Rede social (YouTube, Instagram, TikTok, …) | Sistema externo que recebe o upload e devolve estado e métricas. |
| Provedor do LLM | Sistema externo que recebe só texto e devolve os metadados. |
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

## 6. Requisitos funcionais
| ID | Descrição | Prioridade | Regras ligadas | Critério de aceite (Dado/Quando/Então) | Status |
|---|---|---|---|---|---|
| RF-01 | Importar vídeos arrastando arquivos ou pastas para a janela (pastas varridas recursivamente) ou por seletor de arquivos; vídeo acima de 15 min ou 2 GB entra com aviso de que não há garantia no hardware mínimo (RNF-12). | P0 | RN-01, RN-13 | Dado uma pasta com 2 vídeos válidos e 1 arquivo de texto, quando o usuário a arrasta para a janela, então 2 itens entram na fila com estado `importado` e o arquivo de texto é listado como ignorado com o motivo. | novo |
| RF-02 | Fila em lote persistente: cada item passa pelas etapas configuradas, com estado e progresso visíveis, e a fila sobrevive a fechar e reabrir o app. | P0 | RN-06, RN-11 | Dado 3 itens na fila com 1 em processamento, quando o app é fechado e reaberto, então os 3 itens aparecem com o mesmo estado e o job interrompido é retomado ou reiniciado sem intervenção. | novo |
| RF-03 | Transcrever o áudio do vídeo localmente (Whisper), com idioma detectado ou fixado nas configurações, gerando texto com marcação de tempo por segmento e por palavra. | P0 | RN-01, RN-02 | Dado um vídeo sintético com fala conhecida, quando a transcrição termina, então o item tem texto e segmentos com início e fim em segundos, e nenhuma requisição de rede é feita durante o job. | novo |
| RF-04 | Gerar por rede de destino, com o LLM e só a partir de texto, título, descrição, hashtags e palavras-chave/tags, respeitando os limites de cada rede. O provedor é configurável (Claude, OpenAI ou Gemini, por um adaptador com interface única) e a chave é do usuário. Idioma dos metadados: o da transcrição, salvo outro nas configurações. | P0 | RN-02, RN-04, RN-14 | Dado um item transcrito e YouTube e TikTok como destino, quando o job de metadados termina, então há um conjunto de metadados por rede dentro dos limites de RN-04, e o corpo enviado ao LLM contém só texto (verificado no teste de contrato). | novo |
| RF-05 | Revisar e editar os metadados e as publicações de um item antes de agendar; aprovar ou descartar. | P0 | RN-03, RN-04 | Dado o modo revisão e um item com metadados gerados, quando o usuário edita o título e aprova, então a publicação é agendada com o título editado; sem aprovação, nada é agendado. | novo |
| RF-06 | Modo 100% automático, ligado nas configurações: o item segue da importação ao agendamento sem aprovação. | P0 | RN-03 | Dado o modo automático e uma conta YouTube conectada, quando um vídeo é importado, então ao fim do processamento há uma publicação agendada sem nenhuma ação do usuário. | novo |
| RF-07 | Conectar, listar e desconectar contas de cada rede por OAuth, usando os apps registrados pelo projeto em cada rede; retorno por loopback `127.0.0.1` com PKCE onde a rede aceitar, e pelo serviço de callback (RN-15) onde a rede exigir URL HTTPS ou segredo do app; tokens guardados no cofre do sistema e renovados automaticamente. | P0 | RN-08, RN-15 | Dado o fluxo OAuth simulado, quando o usuário conecta uma conta, então a conta aparece como conectada, o token está no cofre e não aparece no SQLite, nos logs nem em arquivos. | novo |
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
| RF-27 | Retomar após falha ou reinício: jobs interrompidos voltam à fila e uploads retomáveis continuam de onde pararam. | P0 | RN-06, RN-11 | Dado um upload interrompido a 50% e o app reaberto, quando o job é retomado, então o envio continua da posição confirmada pela rede, sem reenviar do início. | novo |

## 7. Regras de negócio
| ID | Regra |
|---|---|
| RN-01 | O vídeo e o áudio nunca saem da máquina, exceto no upload final para a rede escolhida. Nada vai para armazenamento em nuvem. |
| RN-02 | Ao LLM vai só texto: transcrição, título original (nome do arquivo), idioma, rede de destino e instruções. |
| RN-03 | No modo revisão, nenhuma publicação é agendada sem aprovação explícita. No modo automático, o agendamento segue as regras de calendário e cross-posting. |
| RN-04 | Metadados respeitam os limites de cada rede (tamanho de título, legenda, número de hashtags). Metadados fora do limite são ajustados antes do envio e o ajuste aparece na revisão. Valores por rede: EF-Q06. |
| RN-05 | Limpeza (ligada por padrão): depois da confirmação de publicação em todas as redes agendadas para o item, os derivados são apagados. O vídeo bruto só vai para a Lixeira do Windows se o usuário ligar essa opção (desligada por padrão); nunca é apagado em definitivo pelo app. |
| RN-06 | Falhas temporárias: até 5 tentativas com backoff exponencial de ~1, 2, 4, 8 e 16 min mais jitter de até 20%; depois, falha definitiva com notificação. Erro de quota não conta como tentativa: leva a `aguardando_quota` com nova tentativa agendada para a renovação da quota informada pela rede (ou 1 h, se a rede não informar). Nunca loop. |
| RN-07 | Publicação atrasada (PC desligado ou app fechado no horário, sem agendamento nativo na rede): ao voltar, se o atraso for ≤ 2 h, publica na hora e registra o atraso no log; se for > 2 h, não publica e notifica o usuário com as opções "Publicar agora" e "Remarcar para o próximo pico". Quando a rede tem agendamento nativo comprovado (EF-Q05/EF-Q08), o envio é feito antecipadamente e a regra não se aplica. |
| RN-08 | Tokens OAuth e chave do LLM só no cofre do sistema (Electron `safeStorage`); nunca no SQLite, em log ou em arquivo. O motor recebe o token por chamada e não o guarda. |
| RN-09 | Datas guardadas em UTC; exibidas e sugeridas no fuso configurado pelo usuário. |
| RN-10 | Cross-posting: o intervalo entre redes é ≥ 0 minuto; com intervalo 0 as publicações são simultâneas. |
| RN-11 | Uma publicação nunca é enviada duas vezes à mesma conta por causa de retentativa ou retomada: antes de reenviar, o adaptador consulta o estado na rede. |
| RN-12 | Só APIs oficiais e documentadas. Recurso sem API (agendamento nativo, capa, métrica) não é simulado por automação de navegador. |
| RN-13 | Formatos de entrada: qualquer arquivo em que o FFmpeg encontre uma faixa de vídeo; os demais são ignorados com motivo. |
| RN-14 | Metadados no idioma da transcrição, salvo idioma fixado nas configurações. |
| RN-15 | O serviço de callback OAuth (`services/oauth-callback/`, Cloudflare Workers) só troca o código de autorização por tokens usando o segredo do app e os devolve ao app em `127.0.0.1`; não grava tokens, códigos nem dados do usuário, e não registra em log nada além de status HTTP e tempo. Nenhum vídeo passa por ele. |
| RN-17 | Cores da marca (amostradas das imagens do logo, aproximadas): gradiente rosa `#FF3265` → roxo `#822BFF`; texto escuro `#101B2E`; fundo escuro `#0B0F1A`. Mudança de cor ou de logo passa por `/especificar mudanca`. |
| RN-16 | Todo valor padrão da tabela de horários de pico tem fonte registrada (estudo público citado com link); valor sem fonte não entra no padrão. |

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
O usuário escolhe a rede, o app abre o navegador do sistema no consentimento da rede, recebe o retorno em `127.0.0.1` (YouTube e TikTok, com PKCE) ou pelo serviço de callback (Meta, RN-15), obtém os tokens, guarda no cofre e mostra a conta conectada. Erros: consentimento negado, escopo faltando, app da rede sem aprovação (restrições: EF-Q07, EF-Q08).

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
| RNF-07 | Privacidade/LGPD | Nenhum dado do usuário enviado a terceiros além do upload final às redes, do texto ao LLM e do código de autorização ao serviço de callback (RN-15). Sem telemetria. |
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

**Retenção e descarte.** Banco SQLite local por instalação. Derivados ficam na pasta de trabalho até a limpeza (RN-05). Logs locais com rotação (RP-05). Desinstalar não apaga a pasta de trabalho nem o banco sem perguntar.

## 11. Integrações externas
| Sistema | Direção | Formato | Autenticação | Se falhar | Fonte (doc oficial) |
|---|---|---|---|---|---|
| YouTube Data API v3 | saída (upload, agendamento, capa); entrada (estado, métricas) | REST JSON + upload retomável | OAuth 2.0 (app instalado, loopback + PKCE) | RN-06 | https://developers.google.com/youtube/v3/docs/videos/insert ; https://developers.google.com/identity/protocols/oauth2/native-app |
| Instagram (Graph API, Content Publishing) | saída (Reels); entrada (estado, métricas) | REST JSON + upload retomável | OAuth da Meta | RN-06 | https://developers.facebook.com/docs/instagram-platform/content-publishing |
| TikTok Content Posting API | saída (vídeo); entrada (estado) | REST JSON + upload em partes | OAuth TikTok (Login Kit desktop, PKCE) | RN-06 | https://developers.tiktok.com/doc/content-posting-api-reference-direct-post ; https://developers.tiktok.com/doc/login-kit-desktop |
| Serviço de callback OAuth (Cloudflare Workers, do projeto) | ida e volta (código → tokens) | HTTPS JSON | segredo do app como variável do Worker | conexão falha com mensagem; nada a refazer | https://developers.cloudflare.com/workers/ |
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
| Calendário | Semana e mês; arrastar para reagendar. |
| Lista de publicações | Filtros por rede, estado e período; detalhe com log de tentativas. |
| Contas | Redes, contas conectadas, conectar/desconectar, estado do token. |
| Métricas | Por publicação e por rede, data da última coleta. |
| Configurações | Itens de RF-22, com validação (chave do LLM testada antes de salvar; pasta de trabalho gravável). |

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
- Indícios de fonte oficial lidos por busca (páginas não abertas nesta sessão, conferir em EF-Q07/EF-Q08): no YouTube, vídeos enviados por projeto de API não verificado criado após 28/07/2020 ficam restritos a privado até a auditoria; no TikTok, clientes não auditados só publicam com visibilidade privada. Até as auditorias, a publicação real pode ficar só privada.
- Sem homologação: a release vai direto aos usuários; mitigado por smoke test em toda fase.
- Um serviço externo do projeto (callback OAuth) passa a existir; ele não guarda dados (RN-15) e é a única exceção ao "sem servidor".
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

Pendentes (não impedem a Fase 1; cada uma tem tarefa de verificação que a resolve antes de usar o dado). A rede desta sessão de especificação bloqueou developers.google.com, developers.facebook.com e developers.tiktok.com, por isso as fontes abaixo ainda precisam ser lidas:
| ID | Pergunta | Opções | Recomendada | Dono | Prazo |
|---|---|---|---|---|---|
| EF-Q05 | Instagram Graph API e TikTok Content Posting API têm agendamento nativo (data futura) para Reels/vídeo? Fontes: https://developers.facebook.com/docs/instagram-platform/content-publishing ; https://developers.tiktok.com/doc/content-posting-api-reference-direct-post | Sim → envio antecipado; Não → RN-07 com app na bandeja | Tratar como "não" até a fonte confirmar (buscas não acharam parâmetro de agendamento) | F3-1-T01 | antes de F3-2 |
| EF-Q06 | Limites de metadados por rede (título, descrição/legenda, hashtags, tags). Fontes: referência de `videos.insert` (YouTube), Content Publishing (Instagram), Direct Post (TikTok) | Valores da doc oficial | Usar só valores com fonte; sem fonte, bloquear a rede | F2-3-T01 (YouTube), F3-1-T01 (Instagram, TikTok) | antes de F2-2-T05 e F3-2 |
| EF-Q07 | Restrições de cliente não auditado no TikTok (visibilidade, nº de usuários) e se a troca do código exige `client_secret` (decide se o TikTok usa o callback). Fontes: https://developers.tiktok.com/doc/content-sharing-guidelines ; https://developers.tiktok.com/doc/login-kit-desktop | Com segredo → callback; sem segredo → loopback + PKCE | Callback se houver segredo | F3-1-T01 | antes de F3-1-T04 |
| EF-Q08 | YouTube: restrição a privado para projeto não verificado; `status.publishAt` para agendamento; custo de quota do upload; envio de thumbnail. Fontes: https://developers.google.com/youtube/v3/docs/videos/insert ; https://developers.google.com/youtube/v3/docs/thumbnails/set ; https://developers.google.com/identity/protocols/oauth2/native-app | — | Registrar o que a doc diz | F2-3-T01 | antes de F2-3-T03 |
| EF-Q15 | APIs oficiais de publicação de vídeo em Páginas do Facebook e no LinkedIn, escopos e aprovação exigida. Fontes: https://developers.facebook.com/docs/video-api ; https://learn.microsoft.com/linkedin/ | — | Registrar o que a doc diz | F5-T01 | antes de F5-T03 |
| EF-Q18 | Biblioteca de detecção/rastreamento de rosto para o 9:16 (RF-19). | MediaPipe Face Detection; OpenCV (DNN/Haar) | MediaPipe (detecção pronta, roda em CPU) | Usuário, perguntado em F4-T02 | antes de F4-T02 |
| EF-Q19 | Instagram: upload do arquivo local pelo protocolo retomável (`rupload.facebook.com`) sem expor o vídeo em URL pública (RN-01)? Meta aceita redirect só HTTPS (confirma o uso do callback)? | Upload retomável; URL pública | Upload retomável (URL pública violaria RN-01) | F3-1-T01 | antes de F3-2-T01 |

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
| RF-07 | 2-3, 2-4, 3-1 | F2-3-T02, F2-4-T05, F3-1-T02, F3-1-T03, F3-1-T04 |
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
| RN-01, RN-02 | 2-2, 2-4 | F2-2-T02, F2-2-T04, F2-4-T07 |
| RN-03 | 2-4 | F2-4-T03, F2-4-T04 |
| RN-04 | 2-2 | F2-2-T05 |
| RN-05 | 3-3 | F3-3-T06 |
| RN-06 | 2-1 | F2-1-T02 |
| RN-07 | 2-3 | F2-3-T04 |
| RN-08 | 2-3, 2-4 | F2-3-T02, F2-4-T04 |
| RN-09 | 2-1, 3-3 | F2-1-T01, F3-3-T01 |
| RN-10 | 3-3 | F3-3-T02 |
| RN-11 | 2-3, 3-2 | F2-3-T03, F3-2-T01, F3-2-T02 |
| RN-12 | todas as integrações | F2-3-T01, F3-1-T01, F5-T01, F5-T02 |
| RN-13 | 2-2 | F2-2-T01 |
| RN-14 | 2-2 | F2-2-T04 |
| RN-15 | 3-1 | F3-1-T02 |
| RN-16 | 3-3 | F3-3-T01 |
| RNF-01, RNF-12 | 1-3, 2-4 | F1-3-T01, F2-4-T07 |
| RNF-02, RNF-05, RNF-08 | 2-4 | F2-4-T07 |
| RNF-03 | 1-2 | F1-2-T01 |
| RNF-04 | 2-2 | F2-2-T03 |
| RNF-06 | 1-1, 1-2 | F1-1-T02, F1-1-T03, F1-2-T01 |
| RNF-07 | 2-2, 3-1 | F2-2-T04, F3-1-T02 |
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
