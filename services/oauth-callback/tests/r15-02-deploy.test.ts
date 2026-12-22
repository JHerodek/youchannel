/**
 * R15-02: o deploy precisa entregar ao Worker publicado todos os nomes do `Env`.
 * Sem YAML parser no repositório, o workflow é lido por indentação.
 */
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const ler = (caminho: string) =>
  readFileSync(new URL(caminho, import.meta.url), "utf8").replace(/\r\n/g, "\n");

const recuo = (linha: string) => linha.length - linha.trimStart().length;

/** Linhas com recuo maior que o da linha `inicio` (o bloco filho dela). */
function bloco(linhas: string[], inicio: number): string[] {
  const filhas: string[] = [];
  for (const linha of linhas.slice(inicio + 1)) {
    if (linha.trim() !== "" && recuo(linha) <= recuo(linhas[inicio]!)) break;
    if (linha.trim() !== "" && !linha.trim().startsWith("#")) filhas.push(linha);
  }
  return filhas;
}

function filhasDe(linhas: string[], cabecalho: RegExp): string[] {
  const i = linhas.findIndex((l) => cabecalho.test(l.trim()));
  return i < 0 ? [] : bloco(linhas, i);
}

function passoDeDeploy(): string[] {
  const linhas = ler("../../../.github/workflows/oauth-callback.yml").split("\n");
  const passos = linhas.flatMap((l, i) =>
    l.trim().startsWith("- ") ? [[l.replace("- ", "  "), ...bloco(linhas, i)]] : [],
  );
  const deploy = passos.filter((p) =>
    p.some((l) => l.trim().startsWith("uses: cloudflare/wrangler-action@")),
  );
  expect(deploy).toHaveLength(1);
  return deploy[0]!;
}

function nomesDoEnv(): string[] {
  const corpo = /export interface Env \{([^}]*)\}/.exec(ler("../src/index.ts"))?.[1] ?? "";
  return [...corpo.matchAll(/^\s*([A-Z0-9_]+)\??:/gm)].map((m) => m[1]!);
}

describe("R15-02: deploy do Worker", () => {
  const passo = passoDeDeploy();
  const entradas = filhasDe(passo, /^with:$/);
  const lista = (chave: string) =>
    filhasDe(entradas, new RegExp(`^${chave}: \\|$`)).map((l) => l.trim());
  const env = filhasDe(passo, /^env:$/).map((l) => l.trim());

  it("test_rn15_deploy_entrega_todos_os_nomes_do_env", () => {
    const nomes = nomesDoEnv();
    expect(nomes).toEqual(expect.arrayContaining(["META_APP_ID", "TIKTOK_CLIENT_KEY"]));
    const entregues = [...lista("secrets"), ...lista("vars")];
    expect(nomes.filter((n) => !entregues.includes(n))).toEqual([]);
  });

  it("test_rn15_deploy_le_cada_nome_do_github", () => {
    // A action só repassa `vars`/`secrets` que estejam no `env` do passo.
    for (const nome of lista("vars")) {
      expect(env).toContain(`${nome}: \${{ vars.${nome} }}`);
    }
    for (const nome of lista("secrets")) {
      expect(env).toContain(`${nome}: \${{ secrets.${nome} }}`);
    }
  });
});
