# 0004. PyInstaller onedir e FFmpeg baixado no build

- **Situação:** aceita
- **Data:** Sem data registrada
- **Fonte:** `docs/PLANO-DESENVOLVIMENTO.md`

## Contexto

O usuário não instala Python nem FFmpeg.

## Decisão

Motor com PyInstaller `onedir`; FFmpeg baixado no CI, com SHA-256 conferido.

## Consequências

O FFmpeg é um build GPL; o antivírus pode acusar falso positivo no motor.
