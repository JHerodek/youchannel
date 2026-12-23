# 0007. Whisper em int8

- **Situação:** aceita
- **Data:** 2026-12-17
- **Fonte:** `docs/PLANO-DESENVOLVIMENTO.md`

## Contexto

A meta de transcrição (até 1x a duração) falhou no padrão: 1,538x.

## Decisão

Usar `int8`, medido em 0,899x no runner Windows.

## Consequências

Medição feita em CPU, com o modelo `small`.
