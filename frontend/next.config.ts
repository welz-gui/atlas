import type { NextConfig } from "next";

const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";
// API no mesmo endereço do site (caminho relativo) já está em 'self'.
const apiOrigin = apiUrl.startsWith("/") ? "" : new URL(apiUrl).origin;
// O React em desenvolvimento precisa de `eval` para montar as pilhas de erro.
const evalDeDesenvolvimento = process.env.NODE_ENV === "development" ? " 'unsafe-eval'" : "";

// ponytail: scripts com 'unsafe-inline' porque o Next injeta os dele no HTML; nonce exigiria
// renderizar cada página a cada pedido. Quem segura o token aqui é o `connect-src`.
const politica = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${evalDeDesenvolvimento}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  `connect-src 'self' ${apiOrigin}`.trim(),
  // O laudo abre em nova aba como `blob:`, que herda esta política.
  "object-src 'self' blob:",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const config: NextConfig = {
  poweredByHeader: false,
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "Content-Security-Policy", value: politica },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
          // Sem efeito em HTTP, então não atrapalha o desenvolvimento local.
          { key: "Strict-Transport-Security", value: "max-age=31536000" },
        ],
      },
    ];
  },
};

export default config;
