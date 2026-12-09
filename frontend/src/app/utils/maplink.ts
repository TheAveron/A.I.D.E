/**
 * Links to a position of the current map, shared on Discord:
 * /actual?dim=nether&x=120&z=-340&zoom=4&nom=Ma%20base
 *
 * dim is the dimension (overworld if absent), zoom and nom (a name, plain
 * text) are optional. The backend reads the same parameters to write the
 * link's preview (backend/app/core/share_preview.py).
 */
import { CURRENT_MAP_FOLDER, CURRENT_MAP_VARIANTS } from "./maps";

/** Same limit as the backend's preview. */
export const NAME_MAX = 60;

export const MAP_PATH = "/actual";

// Far beyond the world border: anything else is not a position
const COORD_MAX = 30_000_000;

export interface SharedPosition {
    folder: string;
    x: number;
    z: number;
    zoom: number | null;
    name: string;
}

/** One line of plain text, NAME_MAX long at most. */
export function cleanName(value: string | null | undefined): string {
    if (!value) return "";
    return (
        value
            // eslint-disable-next-line no-control-regex
            .replace(/[\u0000-\u001f\u007f]+/g, " ")
            .replace(/\s+/g, " ")
            .trim()
            .slice(0, NAME_MAX)
            .trim()
    );
}

function coordinate(value: string | null): number | null {
    if (value === null || !/^-?\d{1,9}$/.test(value.trim())) return null;
    const n = Number(value.trim());
    return Math.abs(n) <= COORD_MAX ? n : null;
}

/** The map folder of a dimension's name, or null if there is none. */
export function folderOfDimension(param: string | null): string | null {
    if (!param) return CURRENT_MAP_FOLDER;
    const variant = CURRENT_MAP_VARIANTS.find(
        (v) => v.param === param.toLowerCase(),
    );
    return variant?.folder ?? null;
}

export function dimensionOfFolder(folder: string): string {
    return (
        CURRENT_MAP_VARIANTS.find((v) => v.folder === folder)?.param ??
        "overworld"
    );
}

/** The position a link points to, or null if it points to none. */
export function readMapLink(params: URLSearchParams): SharedPosition | null {
    const x = coordinate(params.get("x"));
    const z = coordinate(params.get("z"));
    const folder = folderOfDimension(params.get("dim"));
    if (x === null || z === null || folder === null) return null;
    const zoom = coordinate(params.get("zoom"));
    return {
        folder,
        x,
        z,
        zoom: zoom !== null && zoom >= 0 && zoom <= 30 ? zoom : null,
        name: cleanName(params.get("nom")),
    };
}

/** The full address of a position, to paste anywhere. */
export function mapLink(position: SharedPosition): string {
    const params = new URLSearchParams();
    const dim = dimensionOfFolder(position.folder);
    if (dim !== "overworld") params.set("dim", dim);
    params.set("x", String(Math.round(position.x)));
    params.set("z", String(Math.round(position.z)));
    if (position.zoom !== null) params.set("zoom", String(position.zoom));
    const name = cleanName(position.name);
    if (name) params.set("nom", name);
    return `${window.location.origin}${MAP_PATH}?${params.toString()}`;
}

/** Straight-line distance between two points, in blocks (heights ignored). */
export function distance(a: [number, number], b: [number, number]): number {
    return Math.hypot(b[0] - a[0], b[1] - a[1]);
}

/** Length of a path through the points, in blocks. */
export function pathLength(points: [number, number][]): number {
    let total = 0;
    for (let i = 1; i < points.length; i++) {
        total += distance(points[i - 1], points[i]);
    }
    return total;
}

const BLOCKS = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });

export function formatBlocks(value: number): string {
    const rounded = Math.round(value);
    return `${BLOCKS.format(rounded)} bloc${Math.abs(rounded) > 1 ? "s" : ""}`;
}

/** A difference of coordinates, signed: "+120", "−340", "0". */
export function formatDelta(value: number): string {
    const rounded = Math.round(value);
    if (rounded === 0) return "0";
    return `${rounded > 0 ? "+" : "−"}${BLOCKS.format(Math.abs(rounded))}`;
}
