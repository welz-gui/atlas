import React from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { fetchDocumentQrCode, fetchProjectDocuments } from "@/lib/api";
import DocumentsPage from "./page";

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  fetchDocumentQrCode: vi.fn(),
  fetchProjectDocuments: vi.fn(),
}));
vi.mock("@/lib/auth", () => ({ useAuth: () => ({ can: () => false }) }));
vi.mock("@/lib/useProjects", () => ({
  projectShortLabel: () => "Obra",
  useProjects: () => ({
    projects: [{ id: "p1" }],
    selectedProjectId: "p1",
    setSelectedProjectId: vi.fn(),
    isLoading: false,
    error: null,
  }),
}));

describe("DocumentsPage", () => {
  it("o botão de QR mostra o código do documento", async () => {
    vi.mocked(fetchProjectDocuments).mockResolvedValue([
      { id: "d1", title: "Prancha", version: "v1.0", category: "outros", is_current: true },
    ] as never);
    vi.mocked(fetchDocumentQrCode).mockResolvedValue("<svg/>");
    render(<DocumentsPage />);

    await userEvent.click(await screen.findByRole("button", { name: "QR Code de Prancha (v1.0)" }));

    expect(fetchDocumentQrCode).toHaveBeenCalledWith("d1");
    expect(await screen.findByRole("img", { name: "QR Code de verificação" })).toHaveAttribute(
      "src",
      "data:image/svg+xml;charset=utf-8,%3Csvg%2F%3E"
    );
  });
});
