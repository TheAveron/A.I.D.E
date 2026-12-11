import { useEffect, useLayoutEffect } from "react";
import { useLocation } from "react-router";

import { findActive } from "./navigation";

/**
 * The title of the browser tab. Every tab used to read "Guide de
 * CubeCrusader": the history, bookmarks and screen readers couldn't tell the
 * pages apart.
 *
 * App sets a title from the address (useDefaultTitle, in a layout effect),
 * then a page may replace it with what it shows (usePageTitle: a faction's
 * name...), in a normal effect: layout effects all run first, so the page
 * wins.
 */

const SITE = "Cube Crusader";

/** Pages outside the menus (utils/navigation.ts), by address. */
const TITLES: [string, string][] = [
    ["/actual", "Carte"],
    ["/login", "Connexion"],
    ["/register", "Inscription"],
    ["/connexion/discord", "Connexion"],
    ["/inscription/discord", "Inscription"],
    ["/profile", "Mon profil"],
    ["/parametres", "Paramètres"],
    ["/notifications", "Notifications"],
    ["/admin", "Administration"],
    ["/user/", "Joueur"],
    ["/trains/new", "Nouveau train"],
    ["/schematiques/nouveau", "Nouveau schematic"],
    ["/mentions-legales", "Mentions légales"],
    ["/confidentialite", "Confidentialité"],
];

function setTitle(title: string | null) {
    document.title = title ? `${title} · ${SITE}` : SITE;
}

/** The title of an address, without the site's name; null for the home page. */
export function defaultTitle(pathname: string): string | null {
    if (pathname === "/") return null;
    for (const [path, title] of TITLES) {
        if (path.endsWith("/") ? pathname.startsWith(path) : pathname === path) {
            return title;
        }
    }
    return findActive(pathname).item?.label ?? null;
}

/** In App: the title of the address, before the page says more. */
export function useDefaultTitle() {
    const { pathname } = useLocation();
    useLayoutEffect(() => setTitle(defaultTitle(pathname)), [pathname]);
}

/** In a page: its own title, once known (undefined keeps the default). */
export function usePageTitle(title: string | null | undefined) {
    useEffect(() => {
        if (title) setTitle(title);
    }, [title]);
}
