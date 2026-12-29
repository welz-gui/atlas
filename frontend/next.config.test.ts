import { afterEach, expect, it, vi } from "vitest";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

async function cabecalhos(): Promise<Record<string, string>> {
  const { default: config } = await import("./next.config");
  const [regra] = await config.headers!();
  expect(regra.source).toBe("/:path*");
  return Object.fromEntries(regra.headers.map(({ key, value }) => [key, value]));
}

it("só deixa a página falar com ela mesma e com a API", async () => {
  vi.stubEnv("NEXT_PUBLIC_API_URL", "https://api.exemplo.test/api/v1");

  const enviados = await cabecalhos();

  expect(enviados["Content-Security-Policy"].split("; ")).toContain(
    "connect-src 'self' https://api.exemplo.test"
  );
  expect(enviados["Content-Security-Policy"]).toContain("frame-ancestors 'none'");
  expect(enviados["Content-Security-Policy"]).not.toContain("unsafe-eval");
  expect(enviados["X-Content-Type-Options"]).toBe("nosniff");
  expect(enviados["X-Frame-Options"]).toBe("DENY");
});

it("aceita a API no mesmo endereço do site", async () => {
  vi.stubEnv("NEXT_PUBLIC_API_URL", "/api/v1");

  expect((await cabecalhos())["Content-Security-Policy"].split("; ")).toContain(
    "connect-src 'self'"
  );
});
