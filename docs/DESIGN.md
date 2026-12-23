# Design — YouChannel

Fonte: as telas do app em `app/src/renderer/src/features/` e os textos em `app/src/renderer/src/lib/strings.ts` (pt-BR, centralizados). Este documento descreve o que já existe; mudança de tela passa por `/especificar mudanca`.

## Telas
[PREENCHER: confirmar o componente de navegação entre as telas (não localizado na varredura de `app/src/renderer/src`) e descrever o mapa de navegação com Mermaid.]

| Tela | Arquivo | Para que serve |
|---|---|---|
| Importar vídeos | `features/import/ImportPage.tsx` | Arrastar e soltar os vídeos brutos |
| Revisão | `features/review/ReviewPage.tsx` | Conferir cortes, legendas, metadados e escolher a capa |
| Fila | `features/queue/QueuePage.tsx` | Acompanhar os jobs do motor e as miniaturas |
| Calendário | `features/calendar/CalendarioPage.tsx` | Agendar publicações; histórico por publicação |
| Contas | `features/accounts/ContasPanel.tsx` | Conectar e desconectar redes (OAuth) |
| Compromissos | `features/appointments/CompromissoForm.tsx` | Compromissos e sincronização com a Google Agenda |
| Métricas | `features/metrics/MetricsPage.tsx` | Métricas das publicações |
| Comentários | `features/comments/ComentariosPage.tsx` | Coleta e análise de comentários |
| Configurações | `features/settings/SettingsPage.tsx` | Preferências, limpeza de mídia, regra de cross-posting e picos |

## Estados
- **Vazio:** cada tela mostra a ação para começar (importar, conectar conta). [PREENCHER: texto exato de cada estado vazio, a partir de `strings.ts`.]
- **Carregando:** indicador enquanto o motor responde. [PREENCHER: padrão de loader.]
- **Erro:** `features/shared/ErroDeLeitura.tsx`, com a opção "Tentar de novo" (`TEXTOS.tentarDeNovo`).

## Sistema visual
- Tailwind (`app/`). [PREENCHER: paleta, tipografia e espaçamento, a partir de `app/tailwind.config` e dos componentes em uso.]
- Ícones e marca: `app/resources/` (`logo-youchannel-fundo-claro.webp`, `logo-youchannel-fundo-escuro.webp`).

## Acessibilidade e idioma
- Interface em português do Brasil; textos centralizados em `lib/strings.ts`.
- [PREENCHER: nível de conformidade alvo (ex.: WCAG 2.1 AA) e o que o projeto já testa.]

## Pendências de design
- A tela Sobre não existe (achado R19-V9, tarefa a ser criada).
- Os horários de pico só mostram sugestões (aceitar ou recusar). Editar e restaurar os horários existem só na API (achado R19-V8).
