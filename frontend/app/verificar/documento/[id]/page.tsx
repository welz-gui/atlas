"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { CheckCircle2, XCircle } from "lucide-react";
import { ApiError, DocumentVerification, verifyDocument } from "@/lib/api";
import { fromApi } from "@/lib/dates";
import { LoadingState } from "@/components/StateViews";

/**
 * Destino do QR Code da prancha (§8.3). Sem login: quem está na obra quer saber
 * só se o papel na mão ainda vale.
 *
 * O que vem na query do QR é ignorado de propósito — é a situação do dia em que
 * foi impresso. Vale o que o servidor responde agora.
 */
export default function VerifyDocumentPage() {
  const { id } = useParams<{ id: string }>();
  const [result, setResult] = useState<DocumentVerification | null>(null);
  const [error, setError] = useState<Error | null>(null);

  const load = useCallback(() => {
    setError(null);
    verifyDocument(id).then(setResult, setError);
  }, [id]);

  useEffect(load, [load]);

  const notFound = error instanceof ApiError && (error.status === 404 || error.status === 422);
  const isCurrent = result?.status === "vigente";

  return (
    <main className="min-h-screen flex items-center justify-center p-4">
      <div className="glass-panel rounded-2xl p-6 w-full max-w-sm space-y-5 text-center">
        <h1 className="text-xs font-bold text-cyan-400 uppercase tracking-widest">
          Atlas — verificação de documento
        </h1>

        {!result && !error && <LoadingState label="Verificando..." />}

        {notFound && (
          <p role="alert" className="text-sm text-red-300">
            Documento não encontrado. Não use esta prancha sem confirmar com quem a enviou.
          </p>
        )}

        {error && !notFound && (
          <div role="alert" className="space-y-3 text-sm text-amber-300">
            <p>Não foi possível verificar agora. Sem resposta, não presuma que a versão vale.</p>
            <button
              onClick={load}
              className="px-4 py-2 rounded-xl bg-slate-800 text-slate-200 text-xs font-semibold"
            >
              Tentar de novo
            </button>
          </div>
        )}

        {result && (
          <>
            <div className={isCurrent ? "text-emerald-400" : "text-red-400"}>
              {isCurrent ? (
                <CheckCircle2 className="w-14 h-14 mx-auto" />
              ) : (
                <XCircle className="w-14 h-14 mx-auto" />
              )}
              <p className="text-xl font-bold mt-2">
                {isCurrent ? "Versão vigente" : "Não use esta versão"}
              </p>
              {!isCurrent && result.superseded_at && (
                <p className="text-xs mt-1">
                  Fora de uso desde {fromApi(result.superseded_at).toLocaleDateString("pt-BR")}.
                </p>
              )}
            </div>
            <dl className="space-y-2 border-t border-slate-800 pt-4">
              <div>
                <dt className="text-[11px] text-slate-500">Documento</dt>
                <dd className="text-sm font-bold text-white break-words">{result.title}</dd>
              </div>
              <div>
                <dt className="text-[11px] text-slate-500">Versão</dt>
                <dd className="text-sm font-bold text-white break-words">{result.version}</dd>
              </div>
            </dl>
            <p className="text-[11px] text-slate-400">
              Confira se o nome e a versão são os mesmos impressos na prancha.
            </p>
          </>
        )}
      </div>
    </main>
  );
}
