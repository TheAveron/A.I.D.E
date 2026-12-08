import { useMemo, useState } from "react";

import { useSchematicMaterials } from "../../hooks/schematics/schematics";
import {
    blockLabel,
    downloadText,
    formatStacks,
    materialsText,
} from "../../utils/schematics";
import type { SchematicType } from "../../types/schematics";

type SortKey = "count" | "name";

/**
 * The blocks needed to build a version (air excluded): a table sorted by
 * count or by name, that can be copied or saved as a text file.
 */
export default function MaterialList({
    schematic,
}: {
    schematic: SchematicType;
}) {
    const [chosen, setChosen] = useState<number | null>(null);
    // The current version unless another one was picked (and still exists)
    const number =
        chosen !== null && schematic.versions.some((v) => v.number === chosen)
            ? chosen
            : (schematic.current?.number ?? null);
    const { materials, loading, error } = useSchematicMaterials(
        schematic.schematic_id,
        number,
    );

    const [sortKey, setSortKey] = useState<SortKey>("count");
    const [ascending, setAscending] = useState(false);
    const [copied, setCopied] = useState<"" | "ok" | "failed">("");

    const rows = useMemo(() => {
        const list = (materials ?? []).map((m) => ({
            ...m,
            label: blockLabel(m.name),
        }));
        list.sort((a, b) => {
            const comp =
                sortKey === "count"
                    ? a.count - b.count || b.label.localeCompare(a.label)
                    : a.label.localeCompare(b.label);
            return ascending ? comp : -comp;
        });
        return list;
    }, [materials, sortKey, ascending]);

    if (number === null) return null;

    const sortBy = (key: SortKey) => {
        if (key === sortKey) {
            setAscending(!ascending);
        } else {
            setSortKey(key);
            // The most used first, names from A to Z
            setAscending(key === "name");
        }
    };

    const ariaSort = (key: SortKey) =>
        key === sortKey ? (ascending ? "ascending" : "descending") : undefined;
    const arrow = (key: SortKey) =>
        key === sortKey ? (ascending ? " ↑" : " ↓") : "";

    const text = () => materialsText(schematic.title, number, rows);

    // The clipboard API only exists on HTTPS (or localhost)
    const canCopy = typeof navigator !== "undefined" && !!navigator.clipboard;
    const copy = async () => {
        try {
            await navigator.clipboard.writeText(text());
            setCopied("ok");
        } catch {
            setCopied("failed");
        }
    };

    const save = () => {
        const base =
            schematic.title
                .replace(/[^\p{L}\p{N}_-]+/gu, "_")
                .replace(/^_+|_+$/g, "") || "schematic";
        downloadText(`${base.slice(0, 80)}-v${number}-materiaux.txt`, text());
    };

    return (
        <div className="snippet-container schematics-wide schematic-materials">
            <div className="offers-header">
                <h2>Matériaux</h2>
                {schematic.versions.length > 1 && (
                    <label className="schematic-materials-version">
                        Version{" "}
                        <select
                            value={number}
                            onChange={(e) => {
                                setChosen(Number(e.target.value));
                                setCopied("");
                            }}
                        >
                            {schematic.versions.map((v) => (
                                <option key={v.number} value={v.number}>
                                    v{v.number}
                                </option>
                            ))}
                        </select>
                    </label>
                )}
            </div>

            {error && <p role="alert">{error}</p>}
            {loading && !materials && (
                <p className="empty-state">Chargement…</p>
            )}
            {materials && rows.length === 0 && (
                <p className="empty-state">
                    Ce schematic ne contient que de l&apos;air.
                </p>
            )}

            {rows.length > 0 && (
                <>
                    <p>
                        {rows.length} type{rows.length > 1 ? "s" : ""} de blocs.
                        Les quantités comptent des blocs posés : une porte ou un
                        lit en occupe deux, une dalle double une seule.
                    </p>
                    <div className="table-container">
                        <table>
                            <thead>
                                <tr>
                                    <th aria-sort={ariaSort("name")}>
                                        <button
                                            type="button"
                                            className="schematic-sort"
                                            onClick={() => sortBy("name")}
                                        >
                                            Bloc{arrow("name")}
                                        </button>
                                    </th>
                                    <th aria-sort={ariaSort("count")}>
                                        <button
                                            type="button"
                                            className="schematic-sort"
                                            onClick={() => sortBy("count")}
                                        >
                                            Quantité{arrow("count")}
                                        </button>
                                    </th>
                                    <th>Stacks</th>
                                </tr>
                            </thead>
                            <tbody>
                                {rows.map((m) => (
                                    <tr key={m.name}>
                                        <td title={m.name}>{m.label}</td>
                                        <td>{m.count.toLocaleString("fr-FR")}</td>
                                        <td>{formatStacks(m.count)}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                    <div className="schematic-materials-actions">
                        {canCopy && (
                            <button
                                type="button"
                                className="button button-quiet"
                                onClick={() => void copy()}
                            >
                                Copier la liste
                            </button>
                        )}
                        <button type="button" className="button button-quiet" onClick={save}>
                            Enregistrer en .txt
                        </button>
                    </div>
                    {copied === "ok" && (
                        <p className="schematic-success" role="status">
                            Liste copiée.
                        </p>
                    )}
                    {copied === "failed" && (
                        <p role="alert">
                            La copie a échoué : enregistrez la liste en fichier.
                        </p>
                    )}
                </>
            )}
        </div>
    );
}
