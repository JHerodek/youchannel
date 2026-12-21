# Plano de correção — YouChannel

Em andamento. Gerado e conduzido pelo `/corrigir` (`.claude/skills/corrigir`).

## Configuração
- Gravidade mínima: média (crítica, alta e média entram no plano; baixa vai para "Informativos").
- Limite de rodadas: 5.
- Autorização: commit, push, PR e merge na `main` ("Entrega na `main`" em `.claude/rules/plan-status.md`).

## Linha de base (antes da R1)
Medida em `origin/main` (45fe388) em 2026-12-21.

- `make install`: passa.
- `make lint`: passa.
- `make test`: falhava por ambiente e por um teste (ver abaixo).
  - Motor: 2 testes falhavam por `libEGL.so.1` e `libGLESv2.so.2` ausentes no contêiner Linux. Resolvido instalando `libegl1`, `libgles2` e dependências do sistema (não é código do projeto). Depois: 445 passam.
  - App: `calendario-page.test.tsx > rf13_lista_cancela_publicacao_agendada` falhava de forma determinística. O teste não congelava o relógio, e a publicação de 17/12/2026 saía da semana exibida em 21/12/2026. Corrigido no PR #100 (`fix/FC1-T01-calendario-relogio`), que congela o relógio como os testes vizinhos. Depois: 265 passam.
- CI em `main`: falhava no passo de cobertura mínima (causado pelo teste acima). O passo de e2e não rodava por isso.

### Achado de ambiente (informativo, não entra na R1)
- No PR #100, o CI falhou uma vez no passo "e2e do Electron sob xvfb": `miniaturas.spec.ts > rf20_escolhe_capa` não viu "Motor pronto" em 30 s. Local: o teste passa sozinho, e a suíte e2e inteira passa (20/20) com `xvfb-run`. Um re-run do job passou. Provável lentidão do runner. Monitorar: se voltar a falhar, vira achado de correção (teste de espera ou tempo de subida do motor).

## Corrigidos
- Nenhum achado de auditor ainda (linha de base).

## Descartados
- Nenhum.

## Informativos
- `miniaturas.spec.ts > rf20_escolhe_capa`: falha intermitente no CI (ver acima).

## Rodadas
- Linha de base: PR #100 (`FC1-T01`, correção de teste) — ver acima.
