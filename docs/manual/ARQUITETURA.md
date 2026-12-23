# Arquitetura

## Visão geral

O YouChannel é um app desktop com três partes. O vídeo é processado na máquina do usuário e só sai no upload para a rede escolhida.

```mermaid
flowchart LR
  subgraph PC["Computador do usuário"]
    R["Renderer (React)"] -- "IPC tipado (preload)" --> M["Main (Electron)"]
    M -- "HTTP em 127.0.0.1 + token" --> E["Motor (FastAPI)"]
    E --> Q[("SQLite: dados e fila")]
    E --> P["Whisper, FFmpeg, rosto"]
    M --> C[("Cofre: tokens e chave")]
  end
  M -- "consentimento OAuth" --> N["Redes sociais"]
  M -- "troca de código (Meta e TikTok)" --> W["Worker de callback"]
  E -- "upload, estado, métricas, comentários" --> N
  E -- "só texto" --> L["Provedor de IA"]
  M -- "atualizações" --> G["GitHub Releases"]
```

| Parte | Pasta | Responsabilidade |
|---|---|---|
| Renderer | `app/src/renderer` | Interface. Sem acesso a Node, disco ou tokens (`contextIsolation`, `sandbox`, sem `nodeIntegration`) |
| Preload | `app/src/preload` | Ponte IPC tipada (`contextBridge`); contratos em `app/src/shared` |
| Main | `app/src/main` | Janela, bandeja, ciclo de vida do motor, cofre, OAuth, atualizações, notificações |
| Motor | `engine/src/youchannel_engine` | API REST, fila, pipeline de mídia, agendador, adaptadores das redes |
| Callback | `services/oauth-callback` | Troca o código OAuth pelo segredo do app; não grava nada (RN-15) |

## Ciclo de vida do motor

O main escolhe uma porta livre, gera um token de sessão, inicia o motor e espera o `GET /api/v1/health` por até 15 s. Todas as rotas exigem o token. Se o motor cai, o main tenta reiniciá-lo; se não volta, mostra um erro. No Windows, o encerramento mata também os processos filhos (FFmpeg).

A chave do provedor de IA e os tokens das redes ficam no cofre do sistema. O main os entrega à memória do motor pela API; o motor não os grava.

## Fila e jobs

A fila é uma tabela do SQLite (`jobs`), com workers no próprio motor. Ao reabrir, os jobs interrompidos voltam à fila. Um agendador, a cada segundo, enfileira as publicações vencidas e as rotinas periódicas.

```mermaid
flowchart LR
  I[importar] --> T[transcrever] --> E["cortar_silencios, reenquadrar, legendar (se ligadas)"] --> D[metadados] --> H[gerar_thumbnails] --> V{Modo}
  V -- revisão --> A[aprovação do usuário] --> S[publicação agendada]
  V -- automático --> S
  S --> U[publicar]
```

No modo automático, o agendamento acontece logo depois dos metadados, antes dos quadros e da capa. Outros tipos de job: `baixar_modelo`, `coletar_metricas`, `coletar_comentarios` e `analisar_comentarios` (também na versão semanal).

## Adaptadores

- **Redes** (`publishers/`): interface `Publisher` com `upload`, `schedule` e `status`. O despacho real usa YouTube, Instagram e TikTok. Há adaptadores de Facebook e LinkedIn com testes de contrato, **ainda não ligados** ao app. Kwai não tem adaptador.
- **IA** (`pipeline/metadata/`): Anthropic, OpenAI e Google Gemini, escolhidos nas Configurações.

## Dados e distribuição

O banco, os backups e os logs ficam na pasta de dados do app. O motor vai no instalador com PyInstaller (`onedir`), ao lado do FFmpeg. O `release.yml` gera o instalador no Windows, na tag `v*`, e o `electron-updater` busca as atualizações no GitHub Releases.

Veja também: [modelo de dados](MODELO-DE-DADOS.md), [API](API.md) e [decisões de arquitetura](adr/).
