import { afterEach, describe, expect, it, vi } from "vitest";
import { type Env, tratarRequisicao } from "../src/index";

// Respostas gravadas da Meta (sem chamada real): token de curta duração e troca por longa duração.
const ENV: Env = {
  META_APP_ID: "app-meta-teste",
  META_APP_SECRET: "segredo-meta-teste-123",
  TIKTOK_CLIENT_KEY: "chave-tiktok-teste",
  TIKTOK_CLIENT_SECRET: "segredo-tiktok-teste-456",
};
const ESTADO = "nonce_de_teste_0123456789.52811";
const CODIGO = "codigo-de-autorizacao-sensivel";
const TOKEN_CURTO = "EAAB-token-curto-sensivel";
const TOKEN_LONGO = "EAAB-token-longo-sensivel";
const VALIDADE_LONGA_S = 5184000; // 60 dias, "about 60 days" na documentação da Meta

function pedido(parametros: Record<string, string>): Request {
  const url = new URL("https://oauth.example.workers.dev/callback/meta");
  for (const [k, v] of Object.entries(parametros)) url.searchParams.set(k, v);
  return new Request(url.toString(), { method: "GET" });
}

function respostaJson(corpo: unknown, status = 200): Response {
  return new Response(JSON.stringify(corpo), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/** Primeira chamada = troca do código; segunda = fb_exchange_token. */
function fetchMeta(segunda: Response | Error) {
  let chamadas = 0;
  return vi.fn(async (_url: string | URL, _init?: RequestInit) => {
    if (chamadas++ === 0)
      return respostaJson({
        access_token: TOKEN_CURTO,
        token_type: "bearer",
        expires_in: 3600,
      });
    if (segunda instanceof Error) throw segunda;
    return segunda;
  });
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("token de longa duração da Meta no callback (RN-15, RF-07)", () => {
  it("rn15_meta_longa_duracao_troca_na_mesma_chamada_e_devolve_o_longo", async () => {
    const fetcher = fetchMeta(
      respostaJson({
        access_token: TOKEN_LONGO,
        token_type: "bearer",
        expires_in: VALIDADE_LONGA_S,
      }),
    );
    const r = await tratarRequisicao(
      pedido({ code: CODIGO, state: ESTADO }),
      ENV,
      fetcher,
    );

    expect(r.status).toBe(302);
    const destino = new URL(r.headers.get("Location") ?? "");
    expect(destino.searchParams.get("access_token")).toBe(TOKEN_LONGO);
    expect(destino.searchParams.get("expires_in")).toBe(
      String(VALIDADE_LONGA_S),
    );
    expect(destino.searchParams.get("provedor")).toBe("meta");
    // O token de curta duração não volta ao app.
    expect(r.headers.get("Location")).not.toContain(TOKEN_CURTO);

    expect(fetcher).toHaveBeenCalledTimes(2);
    const longa = new URL((fetcher.mock.calls[1] as unknown as [string])[0]);
    expect(longa.origin + longa.pathname).toBe(
      "https://graph.facebook.com/v27.0/oauth/access_token",
    );
    expect(longa.searchParams.get("grant_type")).toBe("fb_exchange_token");
    expect(longa.searchParams.get("fb_exchange_token")).toBe(TOKEN_CURTO);
    expect(longa.searchParams.get("client_id")).toBe(ENV.META_APP_ID);
    expect(longa.searchParams.get("client_secret")).toBe(ENV.META_APP_SECRET);
  });

  it("rn15_meta_longa_duracao_falha_na_troca_devolve_erro_sem_token", async () => {
    const fetcher = fetchMeta(
      new Response('{"error":{"message":"segredo-errado"}}', { status: 400 }),
    );
    const r = await tratarRequisicao(
      pedido({ code: CODIGO, state: ESTADO }),
      ENV,
      fetcher,
    );

    expect(r.status).toBe(302);
    const destino = new URL(r.headers.get("Location") ?? "");
    expect(destino.searchParams.get("erro")).toBe("troca_falhou");
    expect(destino.searchParams.get("access_token")).toBeNull();
    expect(r.headers.get("Location")).not.toContain(TOKEN_CURTO);
    expect(r.headers.get("Location")).not.toContain("segredo-errado");
  });

  it("rn15_meta_longa_duracao_erro_de_rede_na_longa_devolve_troca_falhou", async () => {
    const fetcher = fetchMeta(new Error("rede caiu"));
    const r = await tratarRequisicao(
      pedido({ code: CODIGO, state: ESTADO }),
      ENV,
      fetcher,
    );
    const destino = new URL(r.headers.get("Location") ?? "");
    expect(destino.searchParams.get("erro")).toBe("troca_falhou");
    expect(destino.searchParams.get("access_token")).toBeNull();
  });

  it("rn15_meta_longa_duracao_nao_registra_token_em_log", async () => {
    const logs: unknown[][] = [];
    const espiões = (["log", "info", "warn", "error", "debug"] as const).map(
      (nivel) =>
        vi.spyOn(console, nivel).mockImplementation((...args: unknown[]) => {
          logs.push(args);
        }),
    );
    const fetcher = fetchMeta(
      respostaJson({
        access_token: TOKEN_LONGO,
        token_type: "bearer",
        expires_in: VALIDADE_LONGA_S,
      }),
    );
    await tratarRequisicao(
      pedido({ code: CODIGO, state: ESTADO }),
      ENV,
      fetcher,
    );
    await tratarRequisicao(
      pedido({ code: CODIGO, state: ESTADO }),
      ENV,
      fetchMeta(new Error("rede caiu")),
    );
    for (const e of espiões) e.mockRestore();

    const texto = JSON.stringify(logs);
    for (const segredo of [
      TOKEN_CURTO,
      TOKEN_LONGO,
      CODIGO,
      ENV.META_APP_SECRET,
    ]) {
      expect(texto).not.toContain(segredo);
    }
  });
});
