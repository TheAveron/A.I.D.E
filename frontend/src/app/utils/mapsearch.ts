import { fold } from "./search";

/**
 * Orders what a search of the map found: names starting with the words
 * first, then names holding them, alphabetically. Case and accents ignored.
 */
export function rankByName<T extends { title: string }>(
    items: T[],
    text: string,
): T[] {
    const wanted = fold(text);
    if (!wanted) return [];
    const scored: [number, T][] = [];
    for (const item of items) {
        const name = fold(item.title);
        const at = name.indexOf(wanted);
        if (at < 0) continue;
        scored.push([at === 0 ? 0 : 1, item]);
    }
    scored.sort(
        (a, b) => a[0] - b[0] || a[1].title.localeCompare(b[1].title, "fr"),
    );
    return scored.map(([, item]) => item);
}
