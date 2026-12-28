"use client";

/** Usuários da organização e as obras que cada cliente acompanha (§8.1, §8.22). */

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Plus } from "lucide-react";
import {
  ApiError,
  CurrentUser,
  UserRole,
  createUser,
  deactivateUser,
  fetchClientProjects,
  fetchUsers,
  reactivateUser,
  setClientProjects,
  setUserPassword,
} from "@/lib/api";
import { ROLE_LABELS, useAuth } from "@/lib/auth";
import { fromApi } from "@/lib/dates";
import { useProjects } from "@/lib/useProjects";
import { ErrorBanner, LoadingState } from "@/components/StateViews";

const PRIMARY =
  "px-4 py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-white text-xs font-bold disabled:opacity-50";
const SECONDARY =
  "px-4 py-2 rounded-xl border border-slate-800 text-slate-300 text-xs font-semibold";
const FIELD =
  "w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-800 text-sm text-white focus:border-cyan-500 outline-none";

// Curador vale para todas as organizações e é concedido no servidor.
const ROLES = (Object.keys(ROLE_LABELS) as UserRole[]).filter((role) => role !== "curator");

function errorText(err: unknown): string {
  return (err instanceof ApiError && err.detail) || (err as Error).message;
}

/** Espelha a recusa do servidor, só para não oferecer o que ele negaria. */
function canSetPassword(me: CurrentUser | null, target: CurrentUser): boolean {
  if (target.id === me?.id || target.role === "curator") return false;
  return target.role !== "owner" || me?.role === "owner";
}

export default function UsersPage() {
  const { user: me } = useAuth();
  const [users, setUsers] = useState<CurrentUser[] | null>(null);
  const [loadError, setLoadError] = useState<Error | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [isCreating, setIsCreating] = useState(false);
  const [linking, setLinking] = useState<CurrentUser | null>(null);
  const [resetting, setResetting] = useState<CurrentUser | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoadError(null);
    try {
      setUsers(await fetchUsers());
    } catch (err) {
      setUsers(null);
      setLoadError(err instanceof Error ? err : new Error(String(err)));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const toggleActive = async (target: CurrentUser) => {
    if (
      target.is_active &&
      !window.confirm(
        `Desativar ${target.name}? A pessoa perde o acesso agora. Você pode reativar depois.`
      )
    )
      return;
    setActionError(null);
    setNotice(null);
    try {
      const updated = await (target.is_active ? deactivateUser : reactivateUser)(target.id);
      setUsers((all) => all && all.map((u) => (u.id === updated.id ? updated : u)));
    } catch (err) {
      setActionError(errorText(err));
    }
  };

  if (loadError instanceof ApiError && loadError.mfaRequired) {
    return (
      <div className="glass-panel rounded-2xl p-6 max-w-xl space-y-4">
        <h1 className="text-sm font-bold text-white">Gerir usuários exige segundo fator</h1>
        <p className="text-xs text-slate-400">
          Ative o segundo fator da sua conta e volte a esta tela.
        </p>
        <Link href="/account" className={`${PRIMARY} inline-block`}>
          Ativar segundo fator
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div className="border-b border-slate-800 pb-6 flex items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Usuários</h1>
          <p className="text-xs text-slate-400 mt-1">
            Quem acessa a organização e quais obras cada cliente acompanha no portal.
          </p>
        </div>
        {users && (
          <button
            onClick={() => setIsCreating(true)}
            className={`${PRIMARY} flex items-center gap-2`}
          >
            <Plus className="w-4 h-4" />
            Novo usuário
          </button>
        )}
      </div>

      {loadError && <ErrorBanner error={loadError} onRetry={load} />}
      {!users && !loadError && <LoadingState label="Carregando usuários..." />}
      {actionError && (
        <p role="alert" className="text-xs text-red-300">
          {actionError}
        </p>
      )}

      {notice && (
        <p role="status" className="text-xs text-emerald-300">
          {notice}
        </p>
      )}

      {users && (
        <div className="glass-panel rounded-2xl overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-slate-500 border-b border-slate-800">
              <tr>
                <th className="p-4 font-semibold">Nome</th>
                <th className="p-4 font-semibold">Papel</th>
                <th className="p-4 font-semibold">Último acesso</th>
                <th className="p-4 font-semibold">Ações</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id} className="border-b border-slate-800/60 last:border-0">
                  <td className="p-4">
                    <p className="font-semibold text-slate-200">{u.name}</p>
                    <p className="text-slate-500">{u.email}</p>
                  </td>
                  <td className="p-4 text-slate-300">{ROLE_LABELS[u.role] ?? u.role}</td>
                  <td className="p-4 text-slate-400">
                    {u.last_login_at
                      ? fromApi(u.last_login_at).toLocaleString("pt-BR")
                      : "Nunca entrou"}
                  </td>
                  <td className="p-4">
                    {u.is_active ? (
                      <div className="flex gap-4">
                        {u.role === "client" && (
                          <button
                            onClick={() => setLinking(u)}
                            className="text-cyan-400 hover:text-cyan-300 font-semibold"
                          >
                            Escolher obras
                          </button>
                        )}
                        {canSetPassword(me, u) && (
                          <button
                            onClick={() => {
                              setActionError(null);
                              setNotice(null);
                              setResetting(u);
                            }}
                            className="text-cyan-400 hover:text-cyan-300 font-semibold"
                          >
                            Definir nova senha
                          </button>
                        )}
                        {u.id !== me?.id && (
                          <button
                            onClick={() => void toggleActive(u)}
                            className="text-red-400 hover:text-red-300 font-semibold"
                          >
                            Desativar
                          </button>
                        )}
                      </div>
                    ) : (
                      <div className="flex gap-4">
                        <span className="text-slate-500">Desativado</span>
                        <button
                          onClick={() => void toggleActive(u)}
                          className="text-cyan-400 hover:text-cyan-300 font-semibold"
                        >
                          Reativar
                        </button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {isCreating && (
        <NewUserModal
          onClose={() => setIsCreating(false)}
          onCreated={(created) => {
            setUsers((all) => [...(all ?? []), created]);
            setIsCreating(false);
            // Cliente sem obra entra num portal vazio: a escolha vem em seguida.
            if (created.role === "client") setLinking(created);
          }}
        />
      )}
      {linking && <ClientProjectsModal client={linking} onClose={() => setLinking(null)} />}
      {resetting && (
        <NewPasswordModal
          target={resetting}
          onClose={() => setResetting(null)}
          onSaved={() => {
            setNotice(
              `Nova senha de ${resetting.name} definida. As sessões abertas foram encerradas.`
            );
            setResetting(null);
          }}
        />
      )}
    </div>
  );
}

function Modal({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="glass-panel rounded-2xl p-6 w-full max-w-lg max-h-full overflow-y-auto space-y-5"
      >
        <h2 className="text-sm font-bold text-white border-b border-slate-800 pb-4">{title}</h2>
        {children}
      </div>
    </div>
  );
}

function NewUserModal({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: (user: CurrentUser) => void;
}) {
  const [form, setForm] = useState({
    name: "",
    email: "",
    role: "client" as UserRole,
    password: "",
  });
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setIsSaving(true);
    setError(null);
    try {
      onCreated(await createUser(form));
    } catch (err) {
      setError(errorText(err));
      setIsSaving(false);
    }
  };

  return (
    <Modal title="Novo usuário">
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && (
          <p role="alert" className="text-xs text-red-300">
            {error}
          </p>
        )}
        <label className="block text-[11px] font-semibold text-slate-400 space-y-1.5">
          <span>Nome</span>
          <input
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            required
            className={FIELD}
          />
        </label>
        <label className="block text-[11px] font-semibold text-slate-400 space-y-1.5">
          <span>E-mail</span>
          <input
            type="email"
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
            required
            autoComplete="off"
            className={FIELD}
          />
        </label>
        <label className="block text-[11px] font-semibold text-slate-400 space-y-1.5">
          <span>Papel</span>
          <select
            value={form.role}
            onChange={(e) => setForm({ ...form, role: e.target.value as UserRole })}
            className={FIELD}
          >
            {ROLES.map((role) => (
              <option key={role} value={role}>
                {ROLE_LABELS[role]}
              </option>
            ))}
          </select>
        </label>
        <label className="block text-[11px] font-semibold text-slate-400 space-y-1.5">
          <span>Senha inicial (mínimo de 10 caracteres)</span>
          <input
            type="password"
            value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })}
            required
            minLength={10}
            autoComplete="new-password"
            className={FIELD}
          />
        </label>
        <div className="flex justify-end gap-3">
          <button type="button" onClick={onClose} className={SECONDARY}>
            Cancelar
          </button>
          <button type="submit" disabled={isSaving} className={PRIMARY}>
            {isSaving ? "Salvando..." : "Criar usuário"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function NewPasswordModal({
  target,
  onClose,
  onSaved,
}: {
  target: CurrentUser;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [password, setPassword] = useState("");
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setIsSaving(true);
    setError(null);
    try {
      await setUserPassword(target.id, password);
      onSaved();
    } catch (err) {
      setError(errorText(err));
      setIsSaving(false);
    }
  };

  return (
    <Modal title={`Nova senha de ${target.name}`}>
      <form onSubmit={handleSubmit} className="space-y-4">
        <p className="text-xs text-slate-400">
          As sessões abertas da pessoa são encerradas e o segundo fator continua valendo. Passe a
          senha por um canal seguro e peça que ela troque em Segurança da conta.
        </p>
        {error && (
          <p role="alert" className="text-xs text-red-300">
            {error}
          </p>
        )}
        <label className="block text-[11px] font-semibold text-slate-400 space-y-1.5">
          <span>Nova senha (mínimo de 10 caracteres)</span>
          {/* Visível de propósito: quem digita precisa repassá-la sem erro. */}
          <input
            type="text"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={10}
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            className={FIELD}
          />
        </label>
        <div className="flex justify-end gap-3">
          <button type="button" onClick={onClose} className={SECONDARY}>
            Cancelar
          </button>
          <button type="submit" disabled={isSaving} className={PRIMARY}>
            {isSaving ? "Salvando..." : "Salvar senha"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function ClientProjectsModal({
  client,
  onClose,
}: {
  client: CurrentUser;
  onClose: () => void;
}) {
  const { projects, isLoading, error: projectsError } = useProjects();
  // `null` até o servidor responder: salvar antes disso apagaria os vínculos.
  const [selected, setSelected] = useState<string[] | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchClientProjects(client.id)
      .then((links) => setSelected(links.project_ids))
      .catch((err) => setError(errorText(err)));
  }, [client.id]);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selected) return;
    setIsSaving(true);
    setError(null);
    try {
      await setClientProjects(client.id, selected);
      onClose();
    } catch (err) {
      setError(errorText(err));
      setIsSaving(false);
    }
  };

  const failure = error ?? (projectsError ? errorText(projectsError) : null);
  const isReady = selected !== null && !isLoading && !projectsError;

  return (
    <Modal title={`Obras de ${client.name}`}>
      <form onSubmit={handleSubmit} className="space-y-4">
        <p className="text-xs text-slate-400">
          O cliente vê no portal só as obras marcadas. Sem nenhuma, o portal fica vazio.
        </p>
        {failure && (
          <p role="alert" className="text-xs text-red-300">
            {failure}
          </p>
        )}
        {!isReady && !failure && <LoadingState label="Carregando obras..." />}
        {isReady && projects.length === 0 && (
          <p className="text-xs text-slate-300">Nenhum empreendimento cadastrado.</p>
        )}
        {isReady &&
          projects.map((project) => (
            <label key={project.id} className="flex items-center gap-3 text-sm text-slate-200">
              <input
                type="checkbox"
                checked={selected.includes(project.id)}
                onChange={(e) =>
                  setSelected(
                    e.target.checked
                      ? [...selected, project.id]
                      : selected.filter((id) => id !== project.id)
                  )
                }
              />
              {project.name}
            </label>
          ))}
        <div className="flex justify-end gap-3">
          <button type="button" onClick={onClose} className={SECONDARY}>
            Cancelar
          </button>
          <button type="submit" disabled={!isReady || isSaving} className={PRIMARY}>
            {isSaving ? "Salvando..." : "Salvar obras"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
