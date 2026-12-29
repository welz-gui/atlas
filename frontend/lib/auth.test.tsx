import React from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fetchCurrentUser, getToken, login, setUnauthorizedHandler } from "@/lib/api";
import { AuthProvider, useAuth } from "./auth";

const rota = vi.hoisted(() => ({ atual: "/projects", replace: vi.fn() }));

vi.mock("next/navigation", () => {
  const router = { replace: rota.replace };
  return { useRouter: () => router, usePathname: () => rota.atual };
});
vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  fetchCurrentUser: vi.fn(),
  getToken: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
  setUnauthorizedHandler: vi.fn(),
}));

const ANA = { id: "1", name: "Ana", role: "owner" } as never;
const BIA = { id: "2", name: "Bia", role: "owner" } as never;

function Tela() {
  const { user, signOut, signIn } = useAuth();
  return (
    <>
      <p>{user?.name ?? "ninguém"}</p>
      <button onClick={signOut}>sair</button>
      <button onClick={() => void signIn("b@b.com", "x")}>entrar</button>
    </>
  );
}

describe("AuthProvider — os dados de uma sessão não passam para a seguinte", () => {
  let queryClient: QueryClient;
  const apagar = vi.fn().mockResolvedValue(true);

  beforeEach(async () => {
    vi.clearAllMocks();
    vi.stubGlobal("caches", {
      keys: vi.fn().mockResolvedValue(["atlas-v1-shell", "atlas-v1-data"]),
      delete: apagar,
    });
    vi.mocked(getToken).mockReturnValue("token");
    vi.mocked(fetchCurrentUser).mockResolvedValue(ANA);
    vi.mocked(login).mockResolvedValue(BIA);

    queryClient = new QueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <Tela />
        </AuthProvider>
      </QueryClientProvider>
    );
    await screen.findByText("Ana");
    queryClient.setQueryData(["projects"], [{ name: "Obra da Ana" }]);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  async function conferirQueLimpou() {
    expect(queryClient.getQueryData(["projects"])).toBeUndefined();
    // Só os dados: a casca da aplicação não é de ninguém e abre sem rede.
    await waitFor(() => expect(apagar.mock.calls).toEqual([["atlas-v1-data"]]));
  }

  it("ao sair", async () => {
    act(() => screen.getByText("sair").click());
    await screen.findByText("ninguém");
    await conferirQueLimpou();
  });

  it("quando o servidor derruba a sessão", async () => {
    const derrubar = vi.mocked(setUnauthorizedHandler).mock.calls.at(-1)![0]!;
    act(() => derrubar());
    await screen.findByText("ninguém");
    await conferirQueLimpou();
  });

  it("ao entrar por cima de uma sessão", async () => {
    act(() => screen.getByText("entrar").click());
    await screen.findByText("Bia");
    await conferirQueLimpou();
  });
});

describe("AuthProvider — a verificação do QR abre para qualquer um", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    rota.atual = "/verificar/documento/d1";
    window.history.pushState({}, "", rota.atual);
  });

  afterEach(() => {
    rota.atual = "/projects";
    window.history.pushState({}, "", "/");
  });

  it.each([
    ["sem sessão", null],
    ["com cliente logado", { id: "3", name: "Caio", role: "client" }],
  ])("não redireciona %s nem quando a sessão cai", async (_caso, user) => {
    vi.mocked(getToken).mockReturnValue(user ? "token" : null);
    vi.mocked(fetchCurrentUser).mockResolvedValue(user as never);

    render(
      <QueryClientProvider client={new QueryClient()}>
        <AuthProvider>
          <Tela />
        </AuthProvider>
      </QueryClientProvider>
    );
    await screen.findByText(user?.name ?? "ninguém");
    act(() => vi.mocked(setUnauthorizedHandler).mock.calls.at(-1)![0]!());

    expect(rota.replace).not.toHaveBeenCalled();
  });
});
