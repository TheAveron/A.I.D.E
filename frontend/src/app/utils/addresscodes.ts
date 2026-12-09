import type { AddressCodeType } from "../types/addresscodes";
import { CURRENT_MAP_FOLDER, CURRENT_MAP_VARIANTS } from "./maps";

/**
 * The code a search is about: "06", "06-mairie" or "06-*" all give "06".
 * Anything else is null (a name to look for).
 */
export function codeOfAddress(text: string): string | null {
    const match = /^\s*(\d{2})(?:\s*-.*)?$/.exec(text);
    return match ? match[1] : null;
}

function fold(text: string): string {
    return text
        .normalize("NFD")
        .replace(/[̀-ͯ]/g, "")
        .toLowerCase();
}

/** Does `entry` answer `search` (a code, an address, or part of a name)? */
export function matchesAddressSearch(
    entry: AddressCodeType,
    search: string,
): boolean {
    const text = search.trim();
    if (!text) return true;
    const code = codeOfAddress(text);
    if (code !== null) return entry.code === code;
    const wanted = fold(text);
    return [entry.holder, entry.place_label, entry.note].some(
        (field) => field !== null && fold(field).includes(wanted),
    );
}

/** "Territoire Arla (Overworld)", "Projet Port", or nothing */
export function describePlace(entry: {
    place_kind: "territory" | "project" | null;
    place_label: string | null;
    map_name: string | null;
}): string | null {
    if (!entry.place_label) return null;
    const kind = entry.place_kind === "project" ? "Projet" : "Territoire";
    // The overworld goes without saying
    const variant = CURRENT_MAP_VARIANTS.find(
        (v) => v.folder === entry.map_name && v.folder !== CURRENT_MAP_FOLDER,
    );
    const map = variant ? ` (${variant.label})` : "";
    return `${kind} ${entry.place_label}${map}`;
}
