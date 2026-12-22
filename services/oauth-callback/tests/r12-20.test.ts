import { describe, expect, it, vi } from "vitest";
import { type Env, tratarRequisicao } from "../src/index";

const ENV: Env = {
  META_APP_ID: "app-meta-teste",
  META_APP_SECRET: "segredo-meta-teste-123",
  TIKTOK_CLIENT_KEY: "chave-tiktok-teste",
  TIKTOK_CLIENT_SECRET: "segredo-tiktok-teste-456",
};

function renovar(fetcher: () => Promise<Response>): Promise<Response> {
  return tratarRequisicao(
    new Request("https://oauth.example.workers.dev/refresh/tiktok", {
      method: "POST",
      body: "refresh_token=rt",
    }),
    ENV,
    vi.fn(fetcher),
  );
}

const json = (corpo: unknown, status: number) => () =>
  Promise.resolve(new Response(JSON.stringify(corpo), { status }));

describe("R12-20 renovação do TikTok no callback", () => {
  it.each([200, 400, 401])(
    "r12-20-invalid_grant_com_status_%i_devolve_401_sem_detalhe",
    async (status) => {
      const r = await renovar(
        json(
          { error: "invalid_grant", error_description: "detalhe-da-rede" },
          status,
        ),
      );
      expect(r.status).toBe(401);
      expect(await r.text()).not.toContain("detalhe-da-rede");
    },
  );

  it.each([429, 500, 502, 503])(
    "r12-20-status_%i_do_tiktok_devolve_502",
    async (status) => {
      const r = await renovar(json({ error: "temporarily_unavailable" }, status));
      expect(r.status).toBe(502);
    },
  );

  it("r12-20-outro_erro_e_falha_de_rede_devolvem_502", async () => {
    expect((await renovar(json({ error: "invalid_client" }, 401))).status).toBe(
      502,
    );
    expect(
      (await renovar(() => Promise.reject(new TypeError("rede")))).status,
    ).toBe(502);
  });
});
