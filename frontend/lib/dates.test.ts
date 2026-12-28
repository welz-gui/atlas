import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fromApi, todayLocal } from "./dates";

describe("datas no fuso de quem usa", () => {
  beforeEach(() => {
    vi.stubEnv("TZ", "America/Sao_Paulo");
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllEnvs();
  });

  it.each([
    ["2026-12-28T01:00:00Z", "2026-12-27"], // 22h do dia 27
    ["2026-12-28T03:00:00Z", "2026-12-28"], // meia-noite do dia 28
  ])("hoje, em %s, é %s", (instante, esperado) => {
    vi.setSystemTime(new Date(instante));
    expect(todayLocal()).toBe(esperado);
  });

  it("lê como UTC o horário que a API manda sem fuso", () => {
    expect(fromApi("2026-12-28T01:00:00.641667").getDate()).toBe(27);
    expect(fromApi("2026-12-28T01:00:00Z").getDate()).toBe(27);
    expect(fromApi("2026-12-27T22:00:00-03:00").getDate()).toBe(27);
  });
});