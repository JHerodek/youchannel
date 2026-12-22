import { readFileSync } from "node:fs";
import { afterEach, describe, expect, it, vi } from "vitest";
import { type Env, lerEstado, tratarRequisicao } from "../src/index";

const ENV: Env = {
  META_APP_ID: "app-meta-teste",
  META_APP_SECRET: "segredo-meta-teste-123",
  TIKTOK_CLIENT_KEY: "chave-tiktok-teste",
  TIKTOK_CLIENT_SECRET: "segredo-tiktok-teste-456",
};
const ESTADO = "nonce_de_teste_0123456789.52811";
const CODIGO = "codigo-de-autorizacao-sensivel";
const TOKEN_META = "EAAB-token-meta-sensivel";
const TOKEN_TIKTOK = "act.token-tiktok-sensivel";

function pedido(caminho: string, parametros: Record<string, string>): Request {
  const url = new URL(`https://oauth.example.workers.dev${caminho}`);
  for (const [k, v] of Object.entries(parametros)) url.searchParams.set(k, v);
  return new Request(url.toString(), { method: "GET" });
}

function respostaJson(corpo: unknown, status = 200): Response {
  return new Response(JSON.stringify(corpo), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function fetchFalso(resposta: Response | Error) {
  return vi.fn(async () => {
    if (resposta instanceof Error) throw resposta;
    return resposta.clone();
  });
}

/** Uma resposta por chamada, na ordem: útil para a Meta (troca do código e depois a de longa duração). */
function fetchSequencia(respostas: Array<Response | Error>) {
  let i = 0;
  return vi.fn(async () => {
    const r = respostas[i++];
    if (r === undefined) throw new Error("chamada inesperada");
    if (r instanceof Error) throw r;
    return r;
  });
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("callback OAuth (RN-15)", () => {
  it("rn15_troca_meta_com_segredo_e_devolve_ao_loopback", async () => {
    // Troca do código (curta) e depois fb_exchange_token (longa), cada uma com resposta própria.
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(
        respostaJson({ access_token: "EAAB-curto", expires_in: 3600 }),
      )
      .mockResolvedValueOnce(
        respostaJson({
          access_token: TOKEN_META,
          token_type: "bearer",
          expires_in: 5000,
        }),
      );
    const r = await tratarRequisicao(
      pedido("/callback/meta", { code: CODIGO, state: ESTADO }),
      ENV,
      fetcher,
    );

    expect(r.status).toBe(302);
    const destino = new URL(r.headers.get("Location") ?? "");
    expect(destino.origin + destino.pathname).toBe(
      "http://127.0.0.1:52811/callback",
    );
    expect(destino.searchParams.get("access_token")).toBe(TOKEN_META);
    expect(destino.searchParams.get("provedor")).toBe("meta");
    expect(destino.searchParams.get("state")).toBe(ESTADO);

    const chamada = new URL((fetcher.mock.calls[0] as unknown as [string])[0]);
    expect(chamada.origin + chamada.pathname).toBe(
      "https://graph.facebook.com/v27.0/oauth/access_token",
    );
    expect(chamada.searchParams.get("client_secret")).toBe(ENV.META_APP_SECRET);
    expect(chamada.searchParams.get("redirect_uri")).toBe(
      "https://oauth.example.workers.dev/callback/meta",
    );
  });

  it("rn15_meta_troca_curta_por_longa_na_mesma_chamada", async () => {
    const fetcher = fetchSequencia([
      respostaJson({ access_token: "EAAB-curto-sensivel", token_type: "bearer", expires_in: 3600 }),
      respostaJson({ access_token: TOKEN_META, token_type: "bearer", expires_in: 5183944 }),
    ]);
    const r = await tratarRequisicao(
      pedido("/callback/meta", { code: CODIGO, state: ESTADO }),
      ENV,
      fetcher,
    );

    expect(fetcher).toHaveBeenCalledTimes(2);
    const longa = new URL((fetcher.mock.calls[1] as unknown as [string])[0]);
    expect(longa.origin + longa.pathname).toBe(
      "https://graph.facebook.com/v27.0/oauth/access_token",
    );
    expect(longa.searchParams.get("grant_type")).toBe("fb_exchange_token");
    expect(longa.searchParams.get("fb_exchange_token")).toBe("EAAB-curto-sensivel");
    expect(longa.searchParams.get("client_secret")).toBe(ENV.META_APP_SECRET);

    const destino = new URL(r.headers.get("Location") ?? "");
    expect(destino.searchParams.get("access_token")).toBe(TOKEN_META);
    expect(destino.searchParams.get("expires_in")).toBe("5183944");
  });

  it("rn15_meta_falha_na_longa_devolve_erro_sem_token", async () => {
    const fetcher = fetchSequencia([
      respostaJson({ access_token: "EAAB-curto-sensivel", expires_in: 3600 }),
      respostaJson({ error: { message: "segredo inválido" } }, 400),
    ]);
    const r = await tratarRequisicao(
      pedido("/callback/meta", { code: CODIGO, state: ESTADO }),
      ENV,
      fetcher,
    );

    const destino = new URL(r.headers.get("Location") ?? "");
    expect(destino.searchParams.get("erro")).toBe("troca_falhou");
    expect(destino.searchParams.get("access_token")).toBeNull();
    expect(destino.toString()).not.toContain("EAAB-curto-sensivel");
  });

  it("rn15_troca_tiktok_com_segredo_em_formulario", async () => {
    const fetcher = fetchFalso(
      respostaJson({
        access_token: TOKEN_TIKTOK,
        refresh_token: "rt-sensivel",
        expires_in: 7200,
        refresh_expires_in: 15552000,
        open_id: "abc",
      }),
    );
    const r = await tratarRequisicao(
      pedido("/callback/tiktok", { code: CODIGO, state: ESTADO }),
      ENV,
      fetcher,
    );

    expect(r.status).toBe(302);
    const destino = new URL(r.headers.get("Location") ?? "");
    expect(destino.searchParams.get("refresh_token")).toBe("rt-sensivel");
    expect(destino.searchParams.get("provedor")).toBe("tiktok");

    const [url, init] = fetcher.mock.calls[0] as unknown as [
      string,
      RequestInit,
    ];
    expect(url).toBe("https://open.tiktokapis.com/v2/oauth/token/");
    expect(init.method).toBe("POST");
    const corpo = new URLSearchParams(String(init.body));
    expect(corpo.get("client_secret")).toBe(ENV.TIKTOK_CLIENT_SECRET);
    expect(corpo.get("client_key")).toBe(ENV.TIKTOK_CLIENT_KEY);
    expect(corpo.get("grant_type")).toBe("authorization_code");
    expect(corpo.get("redirect_uri")).toBe(
      "https://oauth.example.workers.dev/callback/tiktok",
    );
  });

  it("rn15_nao_persiste: o serviço não tem armazenamento e só fala com as redes", async () => {
    const fetcher = fetchFalso(respostaJson({ access_token: TOKEN_META }));
    await tratarRequisicao(
      pedido("/callback/meta", { code: CODIGO, state: ESTADO }),
      ENV,
      fetcher,
    );

    // Só os quatro segredos e identificadores chegam ao Worker: nenhum binding de armazenamento.
    expect(Object.keys(ENV).sort()).toEqual([
      "META_APP_ID",
      "META_APP_SECRET",
      "TIKTOK_CLIENT_KEY",
      "TIKTOK_CLIENT_SECRET",
    ]);
    // A única saída de rede é para os endpoints de troca das redes.
    for (const [url] of fetcher.mock.calls as unknown as [string][]) {
      expect(new URL(String(url)).hostname).toMatch(
        /^(graph\.facebook\.com|open\.tiktokapis\.com)$/,
      );
    }
    // O código-fonte não usa armazenamento persistente nem bindings de escrita.
    const fonte = readFileSync(
      new URL("../src/index.ts", import.meta.url),
      "utf8",
    )
      .replace(/\/\*[\s\S]*?\*\//g, "")
      .replace(/\/\/.*$/gm, "");
    expect(fonte).not.toMatch(
      /\.put\(|\.prepare\(|\bKV\b|\bR2\b|\bD1\b|caches\.|Durable/,
    );
  });

  it("rn15_sem_token_no_log: nenhum console é usado, nem com erro", async () => {
    const logs = [
      vi.spyOn(console, "log"),
      vi.spyOn(console, "info"),
      vi.spyOn(console, "warn"),
      vi.spyOn(console, "error"),
    ];
    await tratarRequisicao(
      pedido("/callback/meta", { code: CODIGO, state: ESTADO }),
      ENV,
      fetchFalso(respostaJson({ access_token: TOKEN_META })),
    );
    await tratarRequisicao(
      pedido("/callback/tiktok", { code: CODIGO, state: ESTADO }),
      ENV,
      fetchFalso(new Error(`falha com ${ENV.TIKTOK_CLIENT_SECRET}`)),
    );
    for (const espiao of logs) expect(espiao).not.toHaveBeenCalled();
  });

  it("rn15_erro_da_rede_nao_vaza_detalhe: falha de troca devolve só o código genérico", async () => {
    const corpoComSegredo = `invalid client_secret ${ENV.META_APP_SECRET}`;
    const r = await tratarRequisicao(
      pedido("/callback/meta", { code: CODIGO, state: ESTADO }),
      ENV,
      fetchFalso(new Response(corpoComSegredo, { status: 400 })),
    );
    const destino = r.headers.get("Location") ?? "";
    expect(r.status).toBe(302);
    expect(destino).toContain("erro=troca_falhou");
    expect(destino).not.toContain(ENV.META_APP_SECRET);
    expect(destino).not.toContain(CODIGO);
  });

  it("rn15_so_devolve_para_loopback: porta fora do padrão ou host estranho não viram redirect", async () => {
    expect(
      (
        await tratarRequisicao(
          pedido("/callback/meta", {
            code: CODIGO,
            state: "nonce_de_teste_0123456789.80",
          }),
          ENV,
        )
      ).status,
    ).toBe(400);
    expect(
      (
        await tratarRequisicao(
          pedido("/callback/meta", {
            code: CODIGO,
            state: "nonce_de_teste_0123456789.70000",
          }),
          ENV,
        )
      ).status,
    ).toBe(400);
    expect(
      (
        await tratarRequisicao(
          pedido("/callback/meta", {
            code: CODIGO,
            state: "http://evil.example/",
          }),
          ENV,
        )
      ).status,
    ).toBe(400);
    expect(
      (await tratarRequisicao(pedido("/callback/meta", { code: CODIGO }), ENV))
        .status,
    ).toBe(400);
    expect(lerEstado(null)).toBeNull();
  });

  it("rn15_erro_da_rede_vira_parametro_de_erro_sanitizado", async () => {
    const r = await tratarRequisicao(
      pedido("/callback/meta", { error: "access_denied", state: ESTADO }),
      ENV,
      fetchFalso(respostaJson({})),
    );
    expect(
      new URL(r.headers.get("Location") ?? "").searchParams.get("erro"),
    ).toBe("access_denied");

    const suspeito = await tratarRequisicao(
      pedido("/callback/meta", { error: "<script>", state: ESTADO }),
      ENV,
    );
    expect(
      new URL(suspeito.headers.get("Location") ?? "").searchParams.get("erro"),
    ).toBe("erro_desconhecido");
  });

  it("rn15_codigo_ausente_devolve_erro_sem_chamar_a_rede", async () => {
    const fetcher = fetchFalso(respostaJson({}));
    const r = await tratarRequisicao(
      pedido("/callback/tiktok", { state: ESTADO }),
      ENV,
      fetcher,
    );
    expect(
      new URL(r.headers.get("Location") ?? "").searchParams.get("erro"),
    ).toBe("codigo_ausente");
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("rn15_metodo_e_rota: só GET em /callback/meta e /callback/tiktok", async () => {
    expect(
      (await tratarRequisicao(pedido("/outra", { state: ESTADO }), ENV)).status,
    ).toBe(404);
    const post = new Request(
      "https://oauth.example.workers.dev/callback/meta",
      { method: "POST" },
    );
    expect((await tratarRequisicao(post, ENV)).status).toBe(405);
  });

  it("rn15_resposta_de_token_sem_access_token_conta_como_falha", async () => {
    const r = await tratarRequisicao(
      pedido("/callback/meta", { code: CODIGO, state: ESTADO }),
      ENV,
      fetchFalso(respostaJson({ outro: 1 })),
    );
    expect(
      new URL(r.headers.get("Location") ?? "").searchParams.get("erro"),
    ).toBe("troca_falhou");
  });

  it("rn15_renovacao_tiktok_usa_segredo_e_devolve_o_novo_par", async () => {
    const fetcher = fetchFalso(
      respostaJson({
        access_token: "at-novo",
        refresh_token: "rt-novo",
        expires_in: 7200,
        refresh_expires_in: 15552000,
        open_id: "abc",
      }),
    );
    const r = await tratarRequisicao(
      new Request("https://oauth.example.workers.dev/refresh/tiktok", {
        method: "POST",
        body: "refresh_token=rt-antigo",
      }),
      ENV,
      fetcher,
    );
    expect(r.status).toBe(200);
    expect(r.headers.get("Cache-Control")).toBe("no-store");
    expect(await r.json()).toMatchObject({
      access_token: "at-novo",
      refresh_token: "rt-novo",
    });
    const [url, init] = fetcher.mock.calls[0] as unknown as [
      string,
      RequestInit,
    ];
    expect(url).toBe("https://open.tiktokapis.com/v2/oauth/token/");
    const corpo = new URLSearchParams(String(init.body));
    expect(corpo.get("grant_type")).toBe("refresh_token");
    expect(corpo.get("client_secret")).toBe(ENV.TIKTOK_CLIENT_SECRET);
    expect(corpo.get("refresh_token")).toBe("rt-antigo");
  });

  it("rn15_renovacao_sem_refresh_token_e_recusada_sem_chamar_a_rede", async () => {
    const fetcher = fetchFalso(respostaJson({}));
    const r = await tratarRequisicao(
      new Request("https://oauth.example.workers.dev/refresh/tiktok", {
        method: "POST",
        body: "",
      }),
      ENV,
      fetcher,
    );
    expect(r.status).toBe(400);
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("rn15_renovacao_falha_devolve_502_sem_detalhe", async () => {
    const r = await tratarRequisicao(
      new Request("https://oauth.example.workers.dev/refresh/tiktok", {
        method: "POST",
        body: "refresh_token=rt",
      }),
      ENV,
      fetchFalso(
        new Response(`erro com ${ENV.TIKTOK_CLIENT_SECRET}`, { status: 400 }),
      ),
    );
    expect(r.status).toBe(502);
    expect(await r.text()).not.toContain(ENV.TIKTOK_CLIENT_SECRET);
  });

  it("rn15_renovacao_so_aceita_post", async () => {
    const r = await tratarRequisicao(
      new Request("https://oauth.example.workers.dev/refresh/tiktok", {
        method: "GET",
      }),
      ENV,
      fetchFalso(respostaJson({})),
    );
    expect(r.status).toBe(405);
  });
});
