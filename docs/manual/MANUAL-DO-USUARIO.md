# Manual do usuário

O YouChannel tem uma única página: as seções aparecem uma abaixo da outra, na ordem deste manual. A instalação está no [README](../../README.md).

No topo ficam o logo, a versão, o botão **Abrir pasta de logs** e o estado do motor (**Iniciando o motor…**, **Motor pronto** ou **O motor não iniciou**). Espere **Motor pronto**.

## Primeira configuração

1. Em **Configurações**, escolha o **Provedor** (Anthropic, OpenAI ou Google Gemini), cole a chave e clique em **Testar e salvar chave**. A chave vai para o cofre do sistema e não aparece de novo. **Modelo do provedor** pode ficar em branco.
2. Em **Modelo de transcrição**, marque **Concordo em baixar o modelo escolhido** e clique em **Baixar modelo**. O download vem do Hugging Face e aparece na **Fila**.
3. Confira **Pasta de trabalho**, **Fuso horário** e **Modo**, e clique em **Salvar configurações**.
4. Em **Contas**, conecte as redes (abaixo).

## Conectar contas

1. Em **Contas**, clique em **Conectar YouTube**, **Conectar Instagram** ou **Conectar TikTok**.
2. Autorize no navegador. Quando a página mostrar "Pode fechar esta aba e voltar ao YouChannel.", volte ao app.

- No TikTok, as publicações saem como **Só eu** (privado) até o TikTok auditar o app.
- Se aparecer **A conexão precisa da sua ação**, use o botão de conectar para reconectar.
- **Desconectar** remove a conta. Publicações dela passam a precisar da sua ação.

## Do vídeo à publicação

1. **Importar vídeos:** arraste arquivos ou pastas, ou use **Escolher arquivos** ou **Escolher pasta**. Arquivos sem vídeo aparecem em **Arquivos ignorados**, com o motivo. Vídeos com mais de 15 min ou 2 GB recebem um aviso: o desempenho não é garantido.
2. **Fila:** acompanhe a importação, a transcrição, a edição, os metadados e a publicação. Conforme o estado do job, há **Pausar**, **Retomar**, **Cancelar** e **Repetir**. Um job em execução não tem ações.
3. **Revisão:** escolha o vídeo. Você pode:
   - mudar as **Etapas de edição** deste vídeo (cortar silêncios, reenquadrar para 9:16, legendas, quadros e capa) e clicar em **Salvar etapas**;
   - assistir ao vídeo que será publicado e escolher a capa (**Usar esta**);
   - ler a transcrição e editar título, descrição, hashtags e tags de cada rede, e clicar em **Salvar metadados**. O contador mostra o limite da rede.
4. Preencha **Agendar para** (no seu horário local) e clique em **Aprovar e agendar**. Nada é agendado sem a sua aprovação. **Descartar** tira o vídeo do fluxo.

No modo **Automático**, o app agenda sem aprovação, com uma conta do YouTube conectada, pela média dos próximos horários de pico (sem pico cadastrado, na próxima hora cheia).

Se aparecer **Aprovado, mas nada foi agendado**, falta conectar a conta. Depois de conectar, use **Agendar nas redes que faltam**.

## Calendário e publicações

- Visões **Semana**, **Mês** e **Lista**. Na lista, filtre por **Rede**, **Estado** e datas.
- Arraste uma publicação para outro dia para reagendar.
- Conforme o estado: **Publicar agora**, **Remarcar para o próximo pico** e **Cancelar publicação**.
- **Ver histórico** mostra as tentativas de envio e o ID na rede.
- Publicações **Atrasadas** são as que passaram do horário (por exemplo, com o computador desligado). Publique agora ou remarque.
- Se um aviso disser que o vídeo já tinha sido enviado com horário, visibilidade ou texto antigos, ajuste direto na rede.

## Compromissos e Google Agenda

1. No calendário, clique num dia para criar um compromisso (**Gravação**, **Reunião**, **Parceria**, **Prazo** ou **Outro**). O fim precisa ser depois do início. O **Lembrete** vira uma notificação do sistema.
2. Para sincronizar, em **Google Agenda**, clique em **Conectar Google Agenda**. O app cria uma agenda **YouChannel** e só lê e grava nela.
3. Escolha **O que sincronizar**. Se a agenda for apagada no Google, use **Recriar agenda**. Se a conexão expirar, use **Reconectar Google Agenda**.
4. De eventos recorrentes criados no Google, só a primeira ocorrência entra no app.

## Comentários

A coleta roda automaticamente nas redes conectadas (YouTube e Instagram). Escolha o período (**Início**, **Fim**, **Aplicar período**) e clique em **Analisar agora**. Só o texto dos comentários vai ao provedor de IA. A seção mostra temas sugeridos, tipos de comentário e o resumo por vídeo.

## Métricas

Clique em **Atualizar métricas** para coletar dados do YouTube. A coleta aparece na **Fila**.

## Cross-posting e horários de pico

- **Regra de cross-posting:** escolha as redes, a ordem (a da marcação) e o **Intervalo entre redes (minutos)**; 0 publica em todas juntas. Vale para agendamentos feitos depois de **Salvar regra**.
- **Horários de pico por rede:** adicione ou remova janelas e clique em **Salvar horários**, ou **Restaurar padrão**.
- **Sugestões de horário de pico:** vêm das suas métricas. **Aceitar** ou **Recusar**; nada muda sem o seu aceite.

## Limpeza e inicialização

- Em **Configurações**, **Limpeza após a publicação** apaga os arquivos gerados depois que todas as redes agendadas confirmam. O vídeo bruto nunca é apagado em definitivo; há a opção de mandá-lo para a Lixeira.
- **Iniciar com o Windows** abre o app com o sistema.
- Fechar a janela deixa o app na bandeja, para publicar no horário. Para encerrar, use **Sair do YouChannel** no menu da bandeja. Com o app encerrado, nada é publicado pelo app.

## Mensagens e o que fazer

| Mensagem | O que fazer |
|---|---|
| O motor não iniciou. / O motor local não respondeu em 15 segundos. | Feche e abra o app; se continuar, reinstale |
| A chave não foi aceita pelo provedor. | Confira a chave e o provedor |
| chave do LLM não configurada | Salve a chave em **Configurações** |
| Aguardando quota | A rede limitou o uso; o app tenta de novo sozinho |
| Falha na publicação | Abra a **Lista** e veja o histórico |
| Publicação precisa da sua ação | Reconecte a conta em **Contas** e remarque |
| Não foi possível atualizar a fila. Tentando de novo… | Espere; se continuar, reabra o app |

Para relatar um problema, abra uma *Issue* no repositório. Não anexe chaves nem tokens.
