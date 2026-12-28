import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  createUser,
  deactivateUser,
  fetchClientProjects,
  fetchUsers,
  reactivateUser,
  setClientProjects,
  setUserPassword,
} from "@/lib/api";
import UsersPage from "./page";

const eu = vi.hoisted(() => ({ id: "dona", role: "owner" }));

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  createUser: vi.fn(),
  deactivateUser: vi.fn(),
  fetchClientProjects: vi.fn(),
  fetchUsers: vi.fn(),
  reactivateUser: vi.fn(),
  setClientProjects: vi.fn(),
  setUserPassword: vi.fn(),
}));
vi.mock("@/lib/auth", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/auth")>()),
  useAuth: () => ({ user: eu }),
}));
vi.mock("@/lib/useProjects", () => ({
  useProjects: () => ({
    projects: [
      { id: "p1", name: "Residencial Um" },
      { id: "p2", name: "Residencial Dois" },
    ],
    isLoading: false,
    error: null,
  }),
}));

const pessoa = (id: string, name: string, role: string) =>
  ({ id, name, role, email: `${id}@atlas.demo`, is_active: true }) as never;
const DONA = pessoa("dona", "Dona", "owner");
const CLIENTE = pessoa("cli", "Carlos", "client");

describe("UsersPage", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    Object.assign(eu, { id: "dona", role: "owner" });
    vi.mocked(fetchUsers).mockResolvedValue([DONA, CLIENTE]);
    vi.mocked(fetchClientProjects).mockResolvedValue({ project_ids: ["p1", "fora-da-lista"] });
    vi.mocked(setClientProjects).mockResolvedValue({ project_ids: [] });
  });

  it("sem segundo fator, leva à tela que o ativa", async () => {
    vi.mocked(fetchUsers).mockRejectedValue(new ApiError("403", 403, "exige", true));
    render(<UsersPage />);
    expect(await screen.findByRole("link", { name: /ativar segundo fator/i })).toHaveAttribute(
      "href",
      "/account"
    );
  });

  it("salva as obras marcadas sem perder vínculo que a tela não mostra", async () => {
    const user = userEvent.setup();
    render(<UsersPage />);
    await user.click(await screen.findByRole("button", { name: /escolher obras/i }));

    expect(await screen.findByLabelText("Residencial Um")).toBeChecked();
    await user.click(screen.getByLabelText("Residencial Dois"));
    await user.click(screen.getByRole("button", { name: /salvar obras/i }));

    expect(setClientProjects).toHaveBeenCalledWith("cli", ["p1", "fora-da-lista", "p2"]);
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("não deixa salvar quando não conseguiu ler os vínculos atuais", async () => {
    vi.mocked(fetchClientProjects).mockRejectedValue(new ApiError("500", 500, "Falhou."));
    const user = userEvent.setup();
    render(<UsersPage />);
    await user.click(await screen.findByRole("button", { name: /escolher obras/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Falhou.");
    expect(screen.getByRole("button", { name: /salvar obras/i })).toBeDisabled();
  });

  it("cliente novo segue direto para a escolha das obras", async () => {
    vi.mocked(createUser).mockResolvedValue(pessoa("novo", "Nina", "client"));
    vi.mocked(fetchClientProjects).mockResolvedValue({ project_ids: [] });
    const user = userEvent.setup();
    render(<UsersPage />);
    await user.click(await screen.findByRole("button", { name: /novo usuário/i }));
    expect(screen.queryByRole("option", { name: /curador/i })).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("Nome"), "Nina");
    await user.type(screen.getByLabelText("E-mail"), "nina@atlas.demo");
    await user.type(screen.getByLabelText(/senha inicial/i), "senha-inicial-1");
    await user.click(screen.getByRole("button", { name: /criar usuário/i }));

    expect(await screen.findByRole("dialog", { name: "Obras de Nina" })).toBeInTheDocument();
  });

  it("só desativa depois de confirmar, e nunca a própria pessoa", async () => {
    const confirmar = vi.spyOn(window, "confirm").mockReturnValue(false);
    vi.mocked(deactivateUser).mockResolvedValue({ ...(CLIENTE as object), is_active: false } as never);
    const user = userEvent.setup();
    render(<UsersPage />);
    const botoes = await screen.findAllByRole("button", { name: /desativar/i });
    expect(botoes).toHaveLength(1);

    await user.click(botoes[0]);
    expect(deactivateUser).not.toHaveBeenCalled();

    confirmar.mockReturnValue(true);
    await user.click(botoes[0]);
    expect(await screen.findByText("Desativado")).toBeInTheDocument();
  });

  it("reativa quem estava desativado", async () => {
    vi.mocked(fetchUsers).mockResolvedValue([
      DONA,
      { ...(CLIENTE as object), is_active: false } as never,
    ]);
    vi.mocked(reactivateUser).mockResolvedValue(CLIENTE);
    const user = userEvent.setup();
    render(<UsersPage />);
    await user.click(await screen.findByRole("button", { name: "Reativar" }));

    expect(reactivateUser).toHaveBeenCalledWith("cli");
    expect(await screen.findByRole("button", { name: "Desativar" })).toBeInTheDocument();
    expect(screen.queryByText("Desativado")).not.toBeInTheDocument();
  });

  it("define a nova senha e avisa como a pessoa entra", async () => {
    vi.mocked(setUserPassword).mockResolvedValue(CLIENTE);
    const user = userEvent.setup();
    render(<UsersPage />);
    await user.click(await screen.findByRole("button", { name: /definir nova senha/i }));
    await user.type(screen.getByLabelText(/^nova senha \(/i), "senha-provisoria-1");
    await user.click(screen.getByRole("button", { name: /salvar senha/i }));

    expect(setUserPassword).toHaveBeenCalledWith("cli", "senha-provisoria-1");
    expect(await screen.findByRole("status")).toHaveTextContent("Nova senha de Carlos definida");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("mostra o motivo quando o servidor recusa a nova senha", async () => {
    vi.mocked(setUserPassword).mockRejectedValue(new ApiError("403", 403, "Só um responsável."));
    const user = userEvent.setup();
    render(<UsersPage />);
    await user.click(await screen.findByRole("button", { name: /definir nova senha/i }));
    await user.type(screen.getByLabelText(/^nova senha \(/i), "senha-provisoria-1");
    await user.click(screen.getByRole("button", { name: /salvar senha/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Só um responsável.");
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("não oferece nova senha onde o servidor recusaria", async () => {
    Object.assign(eu, { id: "adm", role: "admin" });
    vi.mocked(fetchUsers).mockResolvedValue([
      DONA,
      pessoa("adm", "Ana", "admin"),
      pessoa("cur", "Caio", "curator"),
    ]);
    render(<UsersPage />);

    expect(await screen.findByText("Caio")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /definir nova senha/i })).not.toBeInTheDocument();
  });

  it("mostra o motivo quando o servidor recusa desativar", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    vi.mocked(deactivateUser).mockRejectedValue(new ApiError("409", 409, "É o único responsável."));
    const user = userEvent.setup();
    render(<UsersPage />);
    await user.click(await screen.findByRole("button", { name: "Desativar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("É o único responsável.");
  });
});
