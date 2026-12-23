# Design — YouChannel

Fonte: as telas do app em `app/src/renderer/src/features/` e os textos em `app/src/renderer/src/lib/strings.ts` (pt-BR, centralizados). Este documento descreve o que já existe; mudança de tela passa por `/especificar mudanca`.

## Telas
Não há navegação entre telas: `App.tsx` mostra todas as seções abaixo empilhadas numa página só.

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
| Configurações | `features/settings/SettingsPage.tsx` | Preferências do app e do processamento, incluindo a limpeza de mídia |
| Google Agenda | `features/accounts/AgendaGooglePanel.tsx` | Conectar a agenda e escolher o que sincronizar |
| Regra de cross-posting | `features/settings/RegraDeCrosspostPanel.tsx` | Escolher as redes de cada publicação |
| Horários de pico | `features/settings/TabelaDePicoPanel.tsx` | Editar e restaurar a tabela de picos por rede |
| Sugestões de pico | `features/settings/SugestoesDePicoPanel.tsx` | Aceitar ou recusar horários sugeridos |
| Sobre | `features/settings/SobrePanel.tsx` | Logo por tema e versão |

## Estados
- **Vazio:** cada tela mostra a ação para começar (importar, conectar conta). [PREENCHER: texto exato de cada estado vazio, a partir de `strings.ts`.]
- **Carregando:** indicador enquanto o motor responde. [PREENCHER: padrão de loader.]
- **Erro:** `features/shared/ErroDeLeitura.tsx`, com a opção "Tentar de novo" (`TEXTOS.tentarDeNovo`).

## Sistema visual
- Tailwind (`app/`). As cores da marca (RN-17) são tokens em `app/src/renderer/src/index.css` (`@theme`); não há `tailwind.config`. [PREENCHER: tipografia e espaçamento, a partir dos componentes em uso.]
- Ícones e marca: `app/resources/` (`logo-youchannel-fundo-claro.webp`, `logo-youchannel-fundo-escuro.webp`).

## Acessibilidade e idioma
- Interface em português do Brasil; textos centralizados em `lib/strings.ts`.
- [PREENCHER: nível de conformidade alvo (ex.: WCAG 2.1 AA) e o que o projeto já testa.]
