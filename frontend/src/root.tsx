import { Links, Meta, Outlet, Scripts, ScrollRestoration } from "react-router";
import logo from "./assets/images/CC_logo.png";
import { THEME_BOOT_SCRIPT } from "./app/utils/theme";

export function Layout({ children }: { children: React.ReactNode }) {
    return (
        <html lang="fr" data-theme="dark" suppressHydrationWarning>
            <head>
                <meta charSet="UTF-8" />
                <script
                    dangerouslySetInnerHTML={{ __html: THEME_BOOT_SCRIPT }}
                />
                <link rel="icon" type="image/png" href={logo} />
                <meta
                    name="viewport"
                    content="width=device-width, initial-scale=1.0"
                />
                <title>Guide de CubeCrusader</title>
                <Meta />
                <Links />
            </head>
            <body>
                {children}
                <ScrollRestoration />
                <Scripts />
            </body>
        </html>
    );
}

export default function Root() {
    return <Outlet />;
}

/**
 * Last resort, when even the site's frame (header, footer) crashed: a plain
 * message in French. Pages that crash are caught lower, in App.tsx.
 */
export function ErrorBoundary() {
    return (
        <main>
            <h1>Le site n'a pas pu s'afficher</h1>
            <p>
                Rechargez la page ; si l'erreur revient, signalez-la sur
                Discord.
            </p>
            <p>
                <a href="/">Retour à l'accueil</a>
            </p>
        </main>
    );
}
