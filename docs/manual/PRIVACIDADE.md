# Privacidade

> **Rascunho para revisão jurídica.** Este texto descreve o que o código e a especificação fazem. Não é parecer jurídico.

## Resumo

O YouChannel roda no seu computador. Não há conta no YouChannel, servidor que guarde seus dados nem telemetria própria do app. Os vídeos só saem da máquina no upload para a rede que você escolher.

## Dados tratados

| Dado | Finalidade | Onde fica | Para quem vai |
|---|---|---|---|
| Vídeos brutos e derivados | Editar e publicar | Seu computador | Só o vídeo a publicar, para a rede escolhida |
| Transcrição | Legendas e metadados | Banco local | Texto, para o provedor de IA que você escolheu |
| Títulos, descrições, hashtags e agendamentos | Publicar | Banco local | Rede escolhida; publicações agendadas também para o seu Google Agenda, se você ligar |
| Compromissos | Agenda | Banco local | Seu Google Agenda, se você conectar |
| Contas conectadas (nome e ID) | Identificar o destino | Banco local | — |
| Tokens das redes e chave do provedor de IA | Autenticar | Cofre do sistema (no motor, só em memória) | A própria rede ou provedor |
| Comentários (texto, data, curtidas; **sem autor**) | Análise do público | Banco local | Só o texto, para o provedor de IA |
| Métricas | Painel e sugestão de horários | Banco local | — |
| Logs (sem tokens nem chaves) | Diagnóstico | `%APPDATA%\YouChannel\logs`, até 5 arquivos de 10 MB | Ninguém, a não ser que você os envie |

O texto do vídeo e os comentários podem conter dados pessoais (nomes, por exemplo). Eles vão como estão ao provedor de IA; valem os termos desse provedor.

## Outras conexões

- **Serviço de callback** (Cloudflare Workers, do projeto): recebe o código de autorização da Meta e do TikTok, troca pelo token e devolve ao seu computador. Não grava dados (RN-15).
- **GitHub Releases:** consulta e download de atualizações.
- **Hugging Face:** download do modelo de transcrição, só depois da sua confirmação.

Como em qualquer conexão de internet, esses serviços veem o seu endereço IP.

## Permissões pedidas às redes

- **Google (YouTube):** envio de vídeos, leitura e gestão do canal (`youtube.force-ssl`, usado também para comentários) e leitura de métricas (`yt-analytics.readonly`).
- **Google Agenda:** só a agenda criada pelo app (`calendar.app.created`).
- **Instagram (Meta):** dados básicos, publicação, comentários e páginas (`instagram_basic`, `instagram_content_publish`, `instagram_manage_comments`, `pages_read_engagement`, `pages_show_list`).
- **TikTok:** perfil básico e publicação (`user.info.basic`, `video.publish`).

## Retenção e descarte

- Os dados ficam no seu computador até você apagá-los. A limpeza após a publicação, se ligada, apaga os arquivos gerados e pode mandar o vídeo bruto para a Lixeira.
- Cópias do banco (as 5 últimas) ficam em `backups/`.
- Desinstalar o app não apaga o banco nem a pasta de trabalho.
- **A definir na revisão:** prazo de retenção para transcrições, comentários e métricas. Hoje não há expiração automática.

## Seus direitos (LGPD)

Os dados estão com você: é possível acessá-los e apagá-los no próprio computador (a pasta `%APPDATA%\YouChannel` e a pasta de trabalho). Em **Contas**, **Desconectar** apaga o token da conta. Para revogar o acesso, remova o app nas configurações de segurança do Google, da Meta ou do TikTok. O Google Agenda não tem botão de desconectar no app: revogue pela sua conta Google.

Dados já enviados às redes e ao provedor de IA seguem as regras de cada um.

## Base legal e responsável

**A definir na revisão jurídica:** base legal de cada tratamento, papel do projeto e do usuário (controlador e operador) e transferência internacional de dados.

## Contato

Abra uma *Issue* no repositório. *Issues* são públicas: não inclua dados pessoais, chaves nem tokens.
