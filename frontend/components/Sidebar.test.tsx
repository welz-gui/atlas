import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { useAuth } from "@/lib/auth";
import Sidebar from "./Sidebar";

vi.mock("next/navigation", () => ({ usePathname: () => "/" }));
vi.mock("@/lib/auth", () => ({ useAuth: vi.fn() }));

function links(role: string, pode: boolean) {
  vi.mocked(useAuth).mockReturnValue({ user: { role, email: "x" }, can: () => pode } as never);
  render(<Sidebar />);
  return screen.getAllByRole("link").map((link) => link.getAttribute("href"));
}

describe("Sidebar", () => {
  it("mostra Usuários a quem gere a organização", () => {
    expect(links("owner", true)).toContain("/users");
  });

  it("esconde Usuários de quem não gere", () => {
    const hrefs = links("engineer", false);
    expect(hrefs).not.toContain("/users");
    expect(hrefs).toContain("/account");
  });

  it("ao cliente, só o portal e a própria conta", () => {
    expect(links("client", false)).toEqual(["/portal", "/account"]);
  });
});
