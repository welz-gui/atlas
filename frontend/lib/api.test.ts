/**
 * O contrato do cliente HTTP (I13).
 *
 * Aproveitado do PR #17, que foi fechado: os testes estavam certos, a
 * implementação que os acompanhava é que não — ela reescrevia `fetchProjects`
 * com `fetch` cru e devolvia `[]` no catch. Contra o `request()` do `master`,
 * que é o correto, estes mesmos testes passam.
 *
 * O que eles travam, e por que importa:
 *
 * - **falha de rede vira `ApiError`, nunca dado.** Backend fora do ar não pode
 *   ser indistinguível de "o usuário não tem empreendimentos";
 * - **o token vai em toda chamada autenticada.** `fetch` cru esquece o
 *   `Authorization`, e a resposta 401 vira lista vazia se alguém a engolir;
 * - **erro de API preserva o status**, para a interface distinguir 404 de 500.
 *
 * Foi exatamente este defeito que os PRs #17 e #27 tentaram introduzir, e é o
 * mesmo que a Fase A removeu do frontend. Sem estes testes, a CI só verifica
 * que o código compila — e `catch { return [] }` compila.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  createRegulatoryDocument,
  evaluateProject,
  fetchCatalogRules,
  fetchProjects,
  fetchProjectValidations,
  humanize,
  login,
  setToken,
  setUnauthorizedHandler,
  updateProjectIdentity,
} from "./api";

const TOKEN = "token-de-teste";

function respostaOk(body: unknown) {
  return { ok: true, status: 200, json: async () => body };
}

function respostaErro(status: number, detail: string) {
  return { ok: false, status, json: async () => ({ detail }) };
}

describe("request — o contrato do cliente HTTP", () => {
  beforeEach(() => {
    global.fetch = vi.fn();
    setToken(TOKEN);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    setToken(null);
  });

  it("devolve o corpo quando a chamada dá certo", async () => {
    const projetos = [{ id: "1", name: "Residencial de Teste" }];
    (global.fetch as any).mockResolvedValueOnce(respostaOk(projetos));

    await expect(fetchProjects()).resolves.toEqual(projetos);
  });

  it("envia o token em toda chamada autenticada", async () => {
    (global.fetch as any).mockResolvedValueOnce(respostaOk([]));

    await fetchProjects();

    expect(global.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/projects"),
      expect.objectContaining({
        headers: expect.objectContaining({
          Authorization: `Bearer ${TOKEN}`,
        }),
      })
    );
  });

  it("não envia Authorization quando não há token", async () => {
    setToken(null);
    (global.fetch as any).mockResolvedValueOnce(respostaOk([]));

    await fetchProjects();

    const [, init] = (global.fetch as any).mock.calls[0];
    expect(init.headers).not.toHaveProperty("Authorization");
  });

  // --- I13: falha de rede não vira dado -----------------------------------

  it("converte falha de rede em ApiError, e não em lista vazia", async () => {
    (global.fetch as any).mockRejectedValueOnce(new Error("ECONNREFUSED"));

    await expect(fetchProjects()).rejects.toBeInstanceOf(ApiError);
  });

  it("converte TypeError (falha de fetch) em ApiError de conexão com status 0", async () => {
    (global.fetch as any).mockRejectedValueOnce(new TypeError("Failed to fetch"));

    const promise = fetchProjects();
    await expect(promise).rejects.toBeInstanceOf(ApiError);
    await expect(promise).rejects.toHaveProperty("status", 0);
  });

  it("a ApiError de rede carrega status 0", async () => {
    (global.fetch as any).mockRejectedValueOnce(new Error("ECONNREFUSED"));

    // Status 0 distingue "não falei com a API" de "a API respondeu erro".
    await expect(fetchProjects()).rejects.toMatchObject({ status: 0 });
  });

  it("erro de API vira ApiError preservando o status", async () => {
    (global.fetch as any).mockResolvedValueOnce(
      respostaErro(500, "Erro interno")
    );

    await expect(fetchProjects()).rejects.toMatchObject({ status: 500 });
  });

  it("404 chega como 404, para a interface poder distingui-lo", async () => {
    (global.fetch as any).mockResolvedValueOnce(
      respostaErro(404, "Empreendimento não encontrado.")
    );

    await expect(fetchProjects()).rejects.toMatchObject({ status: 404 });
  });

  it("login dispensa o token, porque é quem o obtém", async () => {
    setToken(null);
    // `login` faz duas chamadas: obtém o token e então busca o usuário.
    (global.fetch as any)
      .mockResolvedValueOnce(
        respostaOk({ access_token: "novo", token_type: "bearer" })
      )
      .mockResolvedValueOnce(respostaOk({ id: "u1", email: "e@atlas.demo" }));

    await login("engenharia@atlas.demo", "senha");

    const [, initLogin] = (global.fetch as any).mock.calls[0];
    expect(initLogin.headers).not.toHaveProperty("Authorization");

    // E a chamada seguinte já vai autenticada com o token recém-obtido.
    const [, initMe] = (global.fetch as any).mock.calls[1];
    expect(initMe.headers).toMatchObject({ Authorization: "Bearer novo" });
  });

  it("chama onUnauthorized em erro 401", async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);

    (global.fetch as any).mockResolvedValueOnce(respostaErro(401, "Token inválido"));

    await expect(fetchProjects()).rejects.toMatchObject({ status: 401 });

    expect(handler).toHaveBeenCalled();

    setUnauthorizedHandler(null);
  });
});

describe("updateProjectIdentity", () => {
  beforeEach(() => {
    global.fetch = vi.fn();
    setToken(TOKEN);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    setToken(null);
  });

  it("chama a API com PATCH, URL correta e payload no corpo", async () => {
    const id = "123";
    const payload = { name: "Novo Nome" };
    const projeto = { id, name: "Novo Nome" };

    (global.fetch as any).mockResolvedValueOnce(respostaOk(projeto));

    await expect(updateProjectIdentity(id, payload)).resolves.toEqual(projeto);

    expect(global.fetch).toHaveBeenCalledWith(
      expect.stringContaining(`/projects/${id}`),
      expect.objectContaining({
        method: "PATCH",
        headers: expect.objectContaining({
          "Content-Type": "application/json",
          Authorization: `Bearer ${TOKEN}`,
        }),
        body: JSON.stringify(payload),
      })
    );
  });
});

describe("chamadas finas sobre request", () => {
  beforeEach(() => {
    global.fetch = vi.fn();
    setToken(TOKEN);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    setToken(null);
  });

  it("fetchProjectValidations lê as validações do projeto", async () => {
    const validacoes = [{ id: "val-1", status: "conforme" }];
    (global.fetch as any).mockResolvedValueOnce(respostaOk(validacoes));

    await expect(fetchProjectValidations("proj-123")).resolves.toEqual(validacoes);

    expect(global.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/projects/proj-123/validations"),
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: `Bearer ${TOKEN}` }),
      })
    );
  });

  it("evaluateProject dispara a análise com POST", async () => {
    const relatorio = { score: 100 };
    (global.fetch as any).mockResolvedValueOnce(respostaOk(relatorio));

    await expect(evaluateProject("123")).resolves.toEqual(relatorio);

    expect(global.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/projects/123/evaluate"),
      expect.objectContaining({
        method: "POST",
        headers: expect.objectContaining({ Authorization: `Bearer ${TOKEN}` }),
      })
    );
  });

  it("createRegulatoryDocument envia o documento no corpo de um POST", async () => {
    const payload = { jurisdiction: "BR-RS-4311403", title: "Plano Diretor", doc_type: "lei" };
    const documento = { id: "123", ...payload };
    (global.fetch as any).mockResolvedValueOnce(respostaOk(documento));

    await expect(createRegulatoryDocument(payload)).resolves.toEqual(documento);

    expect(global.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/catalog/documents"),
      expect.objectContaining({
        method: "POST",
        headers: expect.objectContaining({
          "Content-Type": "application/json",
          Authorization: `Bearer ${TOKEN}`,
        }),
        body: JSON.stringify(payload),
      })
    );
  });
});

describe("humanize", () => {
  it.each([
    [null, "—"],
    [undefined, "—"],
    ["", "—"],
    ["recuo_frontal", "recuo frontal"],
    ["em_validacao_tecnica", "em validacao tecnica"],
    ["sem sublinhado", "sem sublinhado"],
    ["___", "   "],
  ])("humanize(%j) -> %j", (entrada, esperado) => {
    expect(humanize(entrada)).toBe(esperado);
  });
});

describe("fetchCatalogRules — a query string", () => {
  beforeEach(() => {
    global.fetch = vi.fn();
    setToken(TOKEN);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    setToken(null);
  });

  async function urlChamada(params?: Parameters<typeof fetchCatalogRules>[0]) {
    (global.fetch as any).mockResolvedValueOnce(respostaOk([]));
    await fetchCatalogRules(params);
    const [url] = (global.fetch as any).mock.calls[0];
    const [caminho, query = ""] = String(url).split("?");
    return { url: String(url), caminho, filtros: Object.fromEntries(new URLSearchParams(query)) };
  }

  it.each([
    ["sem filtro, não manda query string", undefined, {}],
    ["só a jurisdição", { jurisdiction: "BR-RS-4311403" }, { jurisdiction: "BR-RS-4311403" }],
    ["só o estado", { state: "vigente" as const }, { state: "vigente" }],
    [
      "os dois",
      { jurisdiction: "BR-RS-4311403", state: "em_validacao" as const },
      { jurisdiction: "BR-RS-4311403", state: "em_validacao" },
    ],
    ["filtro vazio é ignorado", { jurisdiction: "" }, {}],
  ])("%s", async (_nome, params, esperado) => {
    const { url, caminho, filtros } = await urlChamada(params);

    expect(caminho).toMatch(/\/catalog\/rules$/);
    expect(filtros).toEqual(esperado);
    // Sem filtro, nem um "?" solto no fim da URL.
    expect(url.includes("?")).toBe(Object.keys(esperado).length > 0);
  });

  it("envia o token", async () => {
    await urlChamada({ state: "vigente" });
    expect(global.fetch).toHaveBeenCalledWith(
      expect.any(String),
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: `Bearer ${TOKEN}` }),
      })
    );
  });
});

describe("login com segundo fator", () => {
  beforeEach(() => {
    global.fetch = vi.fn();
    setToken(null);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    setToken(null);
  });

  it("a recusa por falta do fator é distinguível da senha errada", async () => {
    (global.fetch as any).mockResolvedValueOnce({
      ...respostaErro(401, "Código obrigatório."),
      headers: new Headers({ "X-Atlas-MFA-Required": "true" }),
    });
    await expect(login("a@b.com", "x")).rejects.toMatchObject({ status: 401, mfaRequired: true });

    (global.fetch as any).mockResolvedValueOnce({
      ...respostaErro(401, "Senha inválida."),
      headers: new Headers(),
    });
    await expect(login("a@b.com", "x")).rejects.toMatchObject({ mfaRequired: false });
  });

  it("só manda mfa_code quando há código", async () => {
    (global.fetch as any).mockResolvedValue(respostaOk({ access_token: "t" }));

    await login("a@b.com", "x");
    expect(JSON.parse((global.fetch as any).mock.calls[0][1].body)).toEqual({ email: "a@b.com", password: "x" });

    (global.fetch as any).mockClear();
    await login("a@b.com", "x", "123456");
    expect(JSON.parse((global.fetch as any).mock.calls[0][1].body)).toEqual({
      email: "a@b.com",
      password: "x",
      mfa_code: "123456",
    });
  });
});
