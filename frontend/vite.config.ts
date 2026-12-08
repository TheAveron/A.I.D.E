import { existsSync } from "node:fs";
import type { IncomingMessage } from "node:http";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import { reactRouter } from "@react-router/dev/vite";

const publicDir = fileURLToPath(new URL("./public", import.meta.url));

// The site and the API share the origin (no /api prefix). In production the
// backend tells them apart; in development the Vite server does the same
// thing: it keeps page loads (HTML, same rule as _is_page_request in
// backend/main.py), its own modules and the files of public/, and forwards
// every other request (axios calls, /maps) to the backend.
function servedByVite(req: IncomingMessage): boolean {
    const path = (req.url ?? "/").split("?")[0];
    const lastSegment = path.slice(path.lastIndexOf("/") + 1);
    if (
        !lastSegment.includes(".") &&
        req.headers.accept?.includes("text/html")
    ) {
        return true;
    }
    if (/^\/(@|__|src\/|node_modules\/|\.react-router\/)/.test(path)) {
        return true;
    }
    return path !== "/" && !path.includes("..") && existsSync(publicDir + path);
}

// https://vitejs.dev/config/
export default defineConfig(({ command, isPreview }) => ({
    base: "/",
    plugins: [reactRouter()],
    // Dev server only: the build (whose SPA prerender makes requests) and
    // `vite preview` must not reach the backend.
    server:
        command === "serve" && !isPreview
            ? {
                  proxy: {
                      "/": {
                          // AIDE_API_URL is set by compose.yaml (http://backend:8000).
                          target:
                              process.env.AIDE_API_URL ??
                              "http://localhost:8000",
                          bypass: (req: IncomingMessage) =>
                              servedByVite(req) ? req.url : undefined,
                      },
                  },
              }
            : {},
}));
