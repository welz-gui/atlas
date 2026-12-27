import React from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api";
import LoginPage from "./page";

const signIn = vi.fn();
vi.mock("@/lib/auth", () => ({ useAuth: () => ({ signIn, isLoading: false }) }));

const CODIGO = /código do aplicativo/i;

async function entrar() {
  const user = userEvent.setup();
  render(<LoginPage />);
  await user.type(screen.getByLabelText(/e-mail/i), "ana@atlas.demo");
  await user.type(screen.getByLabelText(/senha/i), "uma-senha-longa");
  await user.click(screen.getByRole("button", { name: /entrar/i }));
  return user;
}

describe("LoginPage — segundo fator", () => {
  beforeEach(() => {
    signIn.mockReset();
  });

  it("quem não tem o fator entra sem ver o campo", async () => {
    signIn.mockResolvedValue(undefined);
    await entrar();

    expect(signIn).toHaveBeenCalledWith("ana@atlas.demo", "uma-senha-longa", undefined);
    expect(screen.queryByLabelText(CODIGO)).not.toBeInTheDocument();
  });

  it("pede o código quando o servidor exige, sem acusar erro, e o envia", async () => {
    signIn.mockRejectedValueOnce(new ApiError("401", 401, "Código obrigatório.", true));
    const user = await entrar();

    const campo = await screen.findByLabelText(CODIGO);
    expect(screen.queryByText("Código obrigatório.")).not.toBeInTheDocument();

    signIn.mockResolvedValueOnce(undefined);
    await user.type(campo, " 123456 ");
    await user.click(screen.getByRole("button", { name: /entrar/i }));
    expect(signIn).toHaveBeenLastCalledWith("ana@atlas.demo", "uma-senha-longa", "123456");
  });

  it("código errado vira mensagem e o campo continua na tela", async () => {
    signIn.mockRejectedValue(new ApiError("401", 401, "Código inválido ou já utilizado.", true));
    const user = await entrar();
    await user.type(await screen.findByLabelText(CODIGO), "000000");
    await user.click(screen.getByRole("button", { name: /entrar/i }));

    expect(await screen.findByText("Código inválido ou já utilizado.")).toBeInTheDocument();
    expect(screen.getByLabelText(CODIGO)).toBeInTheDocument();
  });

  it("senha errada não faz o campo aparecer", async () => {
    signIn.mockRejectedValue(new ApiError("401", 401, "E-mail ou senha inválidos."));
    await entrar();

    expect(await screen.findByText("E-mail ou senha inválidos.")).toBeInTheDocument();
    expect(screen.queryByLabelText(CODIGO)).not.toBeInTheDocument();
  });
});
