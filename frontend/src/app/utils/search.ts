import { NAV_SECTIONS, visibleItems } from "./navigation";
import type { SearchHit, SearchResults } from "../types/search";

/** The groups of the search results, in the order they are shown. */
export const SEARCH_GROUPS: [keyof Omit<SearchResults, "query">, string][] = [
    ["factions", "Factions"],
    ["players", "Joueurs"],
    ["stations", "Gares"],
    ["places", "Sur la carte"],
    ["lines", "Lignes"],
    ["trains", "Trains"],
    ["schematics", "Schematics"],
    ["documents", "Documents"],
];

/** Lower case, no accents: "Réseau" and "reseau" are the same word. */
export function fold(text: string): string {
    return text
        .normalize("NFD")
        .replace(/\p{M}/gu, "")
        .toLowerCase()
        .trim();
}

/** The pages of the site (NAV_SECTIONS) whose name holds `query`. */
export function matchPages(
    query: string,
    loggedIn: boolean,
    limit = 5,
): SearchHit[] {
    const wanted = fold(query);
    if (wanted.length < 2) return [];
    const hits: SearchHit[] = [];
    for (const section of NAV_SECTIONS) {
        for (const item of visibleItems(section, loggedIn)) {
            if (fold(item.label).includes(wanted)) {
                hits.push({
                    title: item.label,
                    subtitle: section.label,
                    link: item.to,
                });
            }
        }
    }
    return hits.slice(0, limit);
}
