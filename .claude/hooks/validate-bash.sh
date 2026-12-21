#!/usr/bin/env bash
# PreToolUse hook (Bash): bloqueia force push, push direto na main (explícito ou implícito),
# rm -rf fora do projeto e leitura/edição de .env* pelo Bash (o deny do settings.json só cobre Read/Edit).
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

# 4) Push implícito na main: `git push`, `git push origin` ou `git push origin HEAD` com a main em checkout,
#    e `--all`/`--mirror`/`--branches` (enviam a main junto). Push de tag (`git push origin vX.Y.Z`) passa.
while IFS= read -r seg; do
  case "$seg" in *git*push*) ;; *) continue ;; esac
  read -r -a toks <<< "$seg"
  n=${#toks[@]}
  i=0
  while [ "$i" -lt "$n" ] && [ "${toks[$i]}" != "git" ]; do i=$((i + 1)); done
  [ "$i" -lt "$n" ] || continue
  i=$((i + 1))
  dir="."
  while [ "$i" -lt "$n" ]; do
    case "${toks[$i]}" in
      -C) dir="${toks[$((i + 1))]:-.}"; i=$((i + 2)) ;;
      -c) i=$((i + 2)) ;;
      push) break ;;
      *) i=$n ;;
    esac
  done
  [ "$i" -lt "$n" ] && [ "${toks[$i]}" = "push" ] || continue
  i=$((i + 1))
  positional=()
  while [ "$i" -lt "$n" ]; do
    t="${toks[$i]}"
    case "$t" in
      --all | --mirror | --branches) block "git push $t envia a main junto; empurre só a branch da tarefa." ;;
      --repo | --push-option | -o | --receive-pack | --exec) i=$((i + 1)) ;;
      -*) ;;
      *) positional+=("$t") ;;
    esac
    i=$((i + 1))
  done
  branch="$(git -C "$dir" rev-parse --abbrev-ref HEAD 2>/dev/null || true)"
  [ "$branch" = "main" ] || continue
  if [ "${#positional[@]}" -le 1 ]; then
    block "push implícito com a main em checkout; crie a branch da tarefa e abra um PR."
  fi
  for r in "${positional[@]:1}"; do
    case "$r" in
      HEAD | @) block "push de HEAD com a main em checkout equivale a push na main; use a branch da tarefa." ;;
    esac
  done
done <<< "$(printf '%s' "$norm" | tr ';&|' '\n\n\n')"

# 5) Leitura ou edição de .env* pelo Bash (exceto .env.example). Regra inviolável do CLAUDE.md.
set -f # sem expansão de glob ao separar o comando em palavras
for t in $norm; do
  t="${t//\"/}"
  t="${t//\'/}"
  t="${t##*=}"
  t="${t#[<>]}"
  t="${t#[<>]}"
  base="${t##*/}"
  case "$base" in
    .env.example) ;;
    .env | .env.*) block "ler ou editar $t é proibido (segredos ficam só em variáveis de ambiente); use .env.example para ver os nomes." ;;
  esac
done

exit 0
