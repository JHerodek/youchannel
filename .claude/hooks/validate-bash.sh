#!/usr/bin/env bash
# PreToolUse hook (Bash): bloqueia force push, push direto na main e rm -rf fora do projeto.
#
# ATENÇÃO: filtro por padrão de texto é rede de proteção, não fronteira de segurança.
# A barreira real são as regras `deny` do .claude/settings.json e credenciais de escopo mínimo.
# Merge, tag, release e deploy NÃO são bloqueados aqui: ficam em `ask` no settings.json,
# para que o /implantar funcione com aprovação.

set -u

input="$(cat)"
if command -v jq >/dev/null 2>&1; then
  cmd="$(printf '%s' "$input" | jq -r '.tool_input.command // ""')"
else
  cmd="$(printf '%s' "$input" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("tool_input",{}).get("command",""))')"
fi

project_dir="${CLAUDE_PROJECT_DIR:-$(pwd)}"

block() {
  echo "Bloqueado pelo hook validate-bash: $1" >&2
  exit 2
}

# Normaliza espaços para facilitar os padrões.
norm="$(printf '%s' "$cmd" | tr -s '[:space:]' ' ')"

# 1) Force push (qualquer forma).
if printf '%s' "$norm" | grep -Eq 'git( -C [^ ]+)? push([^;&|]*)( --force| -f( |$)|--force-with-lease| \+[^ ]+)'; then
  block "force push é proibido em qualquer fluxo deste projeto."
fi

# 2) Push direto na main (git push origin main, HEAD:main, refs/heads/main).
if printf '%s' "$norm" | grep -Eq 'git( -C [^ ]+)?( -c [^ ]+)* push [^;&|]*([ :]main( |$)|refs/heads/main)'; then
  block "push direto na branch main é proibido; abra um PR a partir da branch da tarefa."
fi

# 3) rm -rf com alvo fora do projeto.
if printf '%s' "$norm" | grep -Eq '(^|[;&| ])rm -[a-zA-Z]*r[a-zA-Z]*f|(^|[;&| ])rm -[a-zA-Z]*f[a-zA-Z]*r|rm --recursive'; then
  # extrai os alvos depois do rm e de suas opções
  targets="$(printf '%s' "$norm" | sed -E 's/.*rm( -[a-zA-Z-]+)+ //; s/[;&|].*//')"
  for t in $targets; do
    case "$t" in
      /*) abs="$t" ;;
      "~"*) abs="$HOME${t#\~}" ;;
      *) abs="$(pwd)/$t" ;;
    esac
    abs="$(realpath -m "$abs" 2>/dev/null || echo "$abs")"
    case "$abs" in
      "$project_dir"/*) ;;  # dentro do projeto: permitido
      *) block "rm -rf fora do projeto ($t). Só é permitido dentro de $project_dir." ;;
    esac
  done
fi

exit 0
