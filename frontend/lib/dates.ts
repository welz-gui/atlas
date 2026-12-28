/** Data de hoje (AAAA-MM-DD) no fuso de quem usa; `toISOString` daria a de UTC. */
export function todayLocal(): string {
  const now = new Date();
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
  return now.toISOString().slice(0, 10);
}

/** A API manda horário em UTC sem dizer o fuso, e o navegador o leria como local. */
export function fromApi(timestamp: string): Date {
  return new Date(/(Z|[+-]\d{2}:?\d{2})$/.test(timestamp) ? timestamp : `${timestamp}Z`);
}