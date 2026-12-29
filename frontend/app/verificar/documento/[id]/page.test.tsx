import React from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, verifyDocument } from "@/lib/api";
import VerifyDocumentPage from "./page";

vi.mock("next/navigation", () => ({ useParams: () => ({ id: "doc-1" }) }));
vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  verifyDocument: vi.fn(),
}));

const PRANCHA = { title: "Prancha", version: "v1.0", status: "vigente", superseded_at: null };

describe("Verificação pública do documento", () => {
  beforeEach(() => vi.resetAllMocks());

  it("diz que a versão vigente vale", async () => {
    vi.mocked(verifyDocument).mockResolvedValue(PRANCHA);
    render(<VerifyDocumentPage />);
    expect(await screen.findByText("Versão vigente")).toBeInTheDocument();
    expect(verifyDocument).toHaveBeenCalledWith("doc-1");
  });

  it("manda não usar a versão que saiu de uso", async () => {
    vi.mocked(verifyDocument).mockResolvedValue({
      ...PRANCHA,
      status: "obsoleto",
      superseded_at: "2026-12-20T15:00:00",
    });
    render(<VerifyDocumentPage />);
    expect(await screen.findByText("Não use esta versão")).toBeInTheDocument();
    expect(screen.getByText("Fora de uso desde 20/12/2026.")).toBeInTheDocument();
  });

  it("documento desconhecido não vira versão vigente", async () => {
    vi.mocked(verifyDocument).mockRejectedValue(new ApiError("404", 404));
    render(<VerifyDocumentPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Documento não encontrado");
    expect(screen.queryByText("Versão vigente")).not.toBeInTheDocument();
  });

  it("sem resposta, avisa e deixa tentar de novo", async () => {
    vi.mocked(verifyDocument)
      .mockRejectedValueOnce(new ApiError("sem rede", 0))
      .mockResolvedValue(PRANCHA);
    render(<VerifyDocumentPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("Versão vigente")).toBeInTheDocument();
  });
});
