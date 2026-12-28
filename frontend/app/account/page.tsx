"use client";

/**
 * Segurança da conta: segundo fator e senha (§8.1, D2).
 *
 * O segredo e os códigos de recuperação só existem no estado desta tela: nada
 * vai para o cache de consultas nem para o armazenamento do aparelho.
 */

import { useCallback, useEffect, useState } from "react";
import { ShieldAlert, ShieldCheck } from "lucide-react";
import {
  ApiError,
  MfaEnrollment,
  MfaStatus,
  activateMfa,
  changePassword,
  disableMfa,
  enrollMfa,
  fetchMfaStatus,
} from "@/lib/api";
import { fromApi } from "@/lib/dates";
import { ErrorBanner, LoadingState } from "@/components/StateViews";

const PRIMARY =
  "px-4 py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-white text-xs font-bold disabled:opacity-50";

export default function AccountPage() {
  const [status, setStatus] = useState<MfaStatus | null>(null);
  const [loadError, setLoadError] = useState<Error | null>(null);
  const [enrollment, setEnrollment] = useState<MfaEnrollment | null>(null);
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isBusy, setIsBusy] = useState(false);

  const load = useCallback(async () => {
    setLoadError(null);
    try {
      setStatus(await fetchMfaStatus());
    } catch (err) {
      setStatus(null);
      setLoadError(err instanceof Error ? err : new Error(String(err)));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const run = async (action: () => Promise<void>) => {
    setIsBusy(true);
    setError(null);
    try {
      await action();
      setCode("");
    } catch (err) {
      setError((err instanceof ApiError && err.detail) || (err as Error).message);
    } finally {
      setIsBusy(false);
    }
  };

  const submitCode = (label: string, action: () => Promise<void>, maxLength: number) => (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void run(action);
      }}
      className="flex flex-wrap items-end gap-3"
    >
      <label className="block">
        <span className="text-[11px] font-semibold text-slate-400 block mb-1.5">{label}</span>
        <input
          value={code}
          onChange={(e) => setCode(e.target.value)}
          required
          minLength={6}
          maxLength={maxLength}
          autoComplete="one-time-code"
          className="w-64 px-3 py-2 rounded-lg bg-slate-900 border border-slate-800 text-sm text-white focus:border-cyan-500 outline-none"
        />
      </label>
      <button type="submit" disabled={isBusy} className={PRIMARY}>
        {status?.active ? "Desativar" : "Confirmar"}
      </button>
    </form>
  );

  return (
    <div className="space-y-8 max-w-2xl">
      <div className="border-b border-slate-800 pb-6">
        <h1 className="text-2xl font-bold text-white">Segurança da conta</h1>
        <p className="text-xs text-slate-400 mt-1">
          O segundo fator pede, além da senha, um código gerado no seu celular.
        </p>
      </div>

      {loadError && <ErrorBanner error={loadError} onRetry={load} />}
      {!status && !loadError && <LoadingState label="Carregando segurança da conta..." />}

      {status && (
        <section className="glass-panel rounded-2xl p-6 space-y-5">
          <div className="flex items-start gap-3">
            {status.active ? (
              <ShieldCheck className="w-5 h-5 text-emerald-400 shrink-0" />
            ) : (
              <ShieldAlert className="w-5 h-5 text-amber-400 shrink-0" />
            )}
            <div>
              <h2 className="text-sm font-bold text-white">
                {status.active ? "Segundo fator ativo" : "Segundo fator inativo"}
              </h2>
              <p className="text-xs text-slate-400 mt-1">
                {status.active
                  ? `Desde ${status.activated_at ? fromApi(status.activated_at).toLocaleDateString("pt-BR") : "—"}. Códigos de recuperação restantes: ${status.recovery_codes_remaining ?? 0}.`
                  : status.required_for_role
                    ? "Seu papel exige o segundo fator para as ações de gestão e de validação."
                    : "Opcional para o seu papel, e recomendado."}
              </p>
            </div>
          </div>

          {error && (
            <p role="alert" className="text-xs text-red-300">
              {error}
            </p>
          )}

          {recoveryCodes ? (
            <div className="space-y-3">
              <p className="text-xs text-amber-300">
                Guarde estes códigos agora: eles não aparecem de novo. Cada um vale uma vez e
                substitui o celular se você o perder.
              </p>
              <pre className="p-4 rounded-lg bg-slate-900 border border-slate-800 text-sm text-white select-all">
                {recoveryCodes.join("\n")}
              </pre>
              <button onClick={() => setRecoveryCodes(null)} className={PRIMARY}>
                Já guardei os códigos
              </button>
            </div>
          ) : status.active ? (
            submitCode(
              "Código do aplicativo ou de recuperação, para desativar",
              async () => {
                await disableMfa(code.trim());
                await load();
              },
              12
            )
          ) : enrollment ? (
            <div className="space-y-4">
              <p className="text-xs text-slate-300">
                Leia o QR code com um aplicativo autenticador e digite o código de 6 números que
                ele mostrar.
              </p>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={`data:image/svg+xml,${encodeURIComponent(enrollment.qr_svg)}`}
                alt="QR code do segundo fator"
                className="w-52 h-52 rounded-lg bg-white"
              />
              <p className="text-xs text-slate-400">
                Sem câmera? Digite esta chave no aplicativo:{" "}
                <code className="text-slate-200 break-all select-all">{enrollment.secret}</code>
              </p>
              {submitCode(
                "Código do aplicativo",
                async () => {
                  setRecoveryCodes((await activateMfa(code.trim())).recovery_codes);
                  setEnrollment(null);
                  await load();
                },
                10
              )}
            </div>
          ) : (
            <button
              onClick={() => void run(async () => setEnrollment(await enrollMfa()))}
              disabled={isBusy}
              className={PRIMARY}
            >
              Ativar segundo fator
            </button>
          )}
        </section>
      )}

      <PasswordForm />
    </div>
  );
}

const PASSWORD_FIELDS = [
  { key: "current", label: "Senha atual", autoComplete: "current-password", minLength: 1 },
  {
    key: "next",
    label: "Nova senha (mínimo de 10 caracteres)",
    autoComplete: "new-password",
    minLength: 10,
  },
  { key: "repeat", label: "Repita a nova senha", autoComplete: "new-password", minLength: 10 },
] as const;

const EMPTY = { current: "", next: "", repeat: "" };

function PasswordForm() {
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState<string | null>(null);
  const [isDone, setIsDone] = useState(false);
  const [isBusy, setIsBusy] = useState(false);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setIsDone(false);
    if (form.next !== form.repeat) {
      setError("As duas senhas novas não são iguais.");
      return;
    }
    setIsBusy(true);
    setError(null);
    try {
      await changePassword(form.current, form.next);
      setForm(EMPTY);
      setIsDone(true);
    } catch (err) {
      setError((err instanceof ApiError && err.detail) || (err as Error).message);
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="glass-panel rounded-2xl p-6 space-y-4">
      <div>
        <h2 className="text-sm font-bold text-white">Trocar a senha</h2>
        <p className="text-xs text-slate-400 mt-1">
          As sessões abertas em outros aparelhos são encerradas.
        </p>
      </div>
      {error && (
        <p role="alert" className="text-xs text-red-300">
          {error}
        </p>
      )}
      {isDone && (
        <p role="status" className="text-xs text-emerald-300">
          Senha trocada. As outras sessões foram encerradas.
        </p>
      )}
      {PASSWORD_FIELDS.map((field) => (
        <label key={field.key} className="block max-w-sm">
          <span className="text-[11px] font-semibold text-slate-400 block mb-1.5">
            {field.label}
          </span>
          <input
            type="password"
            value={form[field.key]}
            onChange={(e) => setForm({ ...form, [field.key]: e.target.value })}
            required
            minLength={field.minLength}
            autoComplete={field.autoComplete}
            className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-800 text-sm text-white focus:border-cyan-500 outline-none"
          />
        </label>
      ))}
      <button type="submit" disabled={isBusy} className={PRIMARY}>
        {isBusy ? "Salvando..." : "Trocar senha"}
      </button>
    </form>
  );
}
