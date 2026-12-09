import type { DiffLine, DocumentVersionSummary } from "../types/documents";

/** What a version is, in a few words ("Modification", "Restauration de la v2"). */
export function versionLabel(version: DocumentVersionSummary): string {
    switch (version.action) {
        case "created":
            return "Création";
        case "edited":
            return "Modification";
        case "restored":
            return version.restored_from
                ? `Restauration de la v${version.restored_from}`
                : "Restauration";
        case "imported":
            return "Texte antérieur à l'historique";
        default:
            return version.action;
    }
}

export type DiffRow =
    | { kind: "line"; line: DiffLine }
    | { kind: "skip"; id: number; lines: DiffLine[] };

/**
 * The lines to show: every change with `context` unchanged lines around it;
 * longer unchanged stretches are folded into one "skip" row each.
 */
export function foldDiff(lines: DiffLine[], context = 3): DiffRow[] {
    const near = lines.map(() => false);
    lines.forEach((line, i) => {
        if (line.op === "equal") return;
        for (
            let j = Math.max(0, i - context);
            j <= Math.min(lines.length - 1, i + context);
            j++
        ) {
            near[j] = true;
        }
    });

    const rows: DiffRow[] = [];
    let folded: DiffLine[] = [];
    const flush = (id: number) => {
        // Folding a line or two saves nothing: show them
        if (folded.length > 2) rows.push({ kind: "skip", id, lines: folded });
        else folded.forEach((line) => rows.push({ kind: "line", line }));
        folded = [];
    };
    lines.forEach((line, i) => {
        if (near[i]) {
            flush(i);
            rows.push({ kind: "line", line });
        } else {
            folded.push(line);
        }
    });
    flush(lines.length);
    return rows;
}
