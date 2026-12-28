import React from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  activateMfa,
  changePassword,
  disableMfa,
  enrollMfa,
  fetchMfaStatus,
} from "@/lib/api";
import AccountPage from "./page";

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  activateMfa: vi.fn(),
  changePassword: vi.fn(),
  disableMfa: vi.fn(),
  enrollMfa: vi.fn(),
  fetchMfaStatus: vi.fn(),
}));

const INATIVO = { active: false, required_for_role: true };
const ATIVO = {
  active: true,
  required_for_role: true,
  activated_at: "2026-12-28T12:00:00",
  recovery_codes_remaining: 10,
};

describe("AccountPage — segundo fator", () => {
  beforeEach(() => {
    vi.resetAllMocks();
  });

  it("ativa e mantém os códigos de recuperação à vista até a pessoa dispensar", async () => {
    vi.mocked(fetchMfaStatus).mockResolvedValueOnce(INATIVO).mockResolvedValue(ATIVO);
    vi.mocked(enrollMfa).mockResolvedValue({
      secret: "CHAVE",
      provisioning_uri: "otpauth://x",
      qr_svg: "<svg/>",
    });
    vi.mocked(activateMfa)
      .mockRejectedValueOnce(new ApiError("400", 400, "Código inválido."))
      .mockResolvedValue({ recovery_codes: ["AAAAA-11111", "BBBBB-22222"] });
    const user = userEvent.setup();
    render(<AccountPage />);

    await user.click(await screen.findByRole("button", { name: /ativar segundo fator/i }));
    expect(await screen.findByAltText(/qr code/i)).toHaveAttribute(
      "src",
      "data:image/svg+xml,%3Csvg%2F%3E"
    );
    expect(screen.getByText("CHAVE")).toBeInTheDocument();

    // Código errado não descarta o cadastro: a pessoa tenta o próximo.
    await user.type(screen.getByLabelText("Código do aplicativo"), "000000");
    await user.click(screen.getByRole("button", { name: /confirmar/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Código inválido.");
    expect(screen.getByAltText(/qr code/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /confirmar/i }));
    expect(await screen.findByText(/AAAAA-11111/)).toBeInTheDocument();
    expect(await screen.findByText("Segundo fator ativo")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /já guardei/i }));
    expect(screen.queryByText(/AAAAA-11111/)).not.toBeInTheDocument();
  });

  it("desativar exige o código", async () => {
    vi.mocked(fetchMfaStatus).mockResolvedValueOnce(ATIVO).mockResolvedValue(INATIVO);
    vi.mocked(disableMfa).mockResolvedValue(undefined);
    const user = userEvent.setup();
    render(<AccountPage />);

    await user.type(await screen.findByLabelText(/para desativar/i), "123456");
    await user.click(screen.getByRole("button", { name: /^desativar/i }));

    expect(disableMfa).toHaveBeenCalledWith("123456");
    expect(await screen.findByText("Segundo fator inativo")).toBeInTheDocument();
  });
});

describe("AccountPage — senha", () => {
  async function preencher(nova: string, repetida: string) {
    vi.resetAllMocks();
    vi.mocked(fetchMfaStatus).mockResolvedValue(INATIVO);
    const user = userEvent.setup();
    render(<AccountPage />);
    await user.type(screen.getByLabelText("Senha atual"), "senha-de-agora");
    await user.type(screen.getByLabelText(/^nova senha/i), nova);
    await user.type(screen.getByLabelText(/repita/i), repetida);
    return () => user.click(screen.getByRole("button", { name: /trocar senha/i }));
  }

  it("erro de digitação na senha nova não chega ao servidor", async () => {
    const enviar = await preencher("senha-nova-123", "senha-nova-124");
    await enviar();
    expect(await screen.findByRole("alert")).toHaveTextContent("não são iguais");
    expect(changePassword).not.toHaveBeenCalled();
  });

  it("troca, avisa e limpa os campos", async () => {
    const enviar = await preencher("senha-nova-123", "senha-nova-123");
    await enviar();
    expect(changePassword).toHaveBeenCalledWith("senha-de-agora", "senha-nova-123");
    expect(await screen.findByRole("status")).toHaveTextContent("Senha trocada");
    expect(screen.getByLabelText("Senha atual")).toHaveValue("");
  });

  it("mostra a recusa do servidor", async () => {
    const enviar = await preencher("senha-nova-123", "senha-nova-123");
    vi.mocked(changePassword).mockRejectedValue(new ApiError("400", 400, "Senha atual incorreta."));
    await enviar();
    expect(await screen.findByRole("alert")).toHaveTextContent("Senha atual incorreta.");
  });
});
