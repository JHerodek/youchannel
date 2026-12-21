#!/usr/bin/env bash
# Imprime a linha de progresso do plano, contando as caixas (nunca de memória).
# Uso: .claude/scripts/plan-progress.sh [prefixo]   ex.: F3-2, F2, FC1, FV, FD, FP
# Conta as linhas de tarefa (`- [ ]`, `- [~]`, `- [x]` seguidas de um ID) de
# docs/PLANO-DESENVOLVIMENTO.md e, se existir, docs/PLANO-CORRECAO.md.
# Uma linha `- [ ]` com "BLOQUEADA" conta como bloqueada. Regras: .claude/rules/plan-status.md.

set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
prefix="${1:-}"

files=("$root/docs/PLANO-DESENVOLVIMENTO.md")
[ -f "$root/docs/PLANO-CORRECAO.md" ] && files+=("$root/docs/PLANO-CORRECAO.md")

awk -v prefix="$prefix" '
  # Linha de tarefa: "- [ ] ID ...", "- [~] ID ...", "- [x] ID ...".
  match($0, /^- \[[ x~]\] F[0-9A-Z]*(-[0-9]+)?-T[0-9]+[a-z]?([^0-9A-Za-z]|$)/) {
    state = substr($0, 4, 1)
    rest = substr($0, 7)
    id = rest; sub(/[^0-9A-Za-z-].*$/, "", id)
    if (seen[id]++) next
    total++
    blocked = (state == " " && $0 ~ /BLOQUEADA/)
    if (state == "x") done++
    else if (state == "~") delivered++
    else if (blocked) { nblocked++; blist = blist (blist ? ", " : "") id }
    if (prefix != "" && index(id, prefix "-") == 1) {
      ptotal++
      if (state == "x" || state == "~") pdone++
    }
  }
  function pct(a, b) { return b ? int(a * 100 / b + 0.5) : 0 }
  END {
    feitas = done + delivered
    line = sprintf("Progresso: %d/%d tarefas (%d%%): %d concluídas, %d entregues, %d bloqueada%s",
      feitas, total, pct(feitas, total), done, delivered, nblocked, (nblocked == 1 ? "" : "s"))
    if (nblocked) line = line " (" blist ")"
    if (prefix != "") {
      label = prefix
      if (prefix ~ /^F[0-9]/) label = "Fase " substr(prefix, 2)
      line = line sprintf(" | %s: %d/%d (%d%%)", label, pdone, ptotal, pct(pdone, ptotal))
    }
    print line
  }
' "${files[@]}"
