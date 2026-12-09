import { useEffect, useRef, useState } from "react";

import {
    NAME_MAX,
    formatBlocks,
    formatDelta,
    mapLink,
    pathLength,
} from "../../utils/maplink";
import type { SharedPosition } from "../../utils/maplink";

/** How the link left: copied, shared by the phone, or to copy by hand. */
type Outcome = "copied" | "shared" | "manual" | null;

/**
 * "Copier le lien" and "Mesurer d'ici", at the bottom of the card of what is
 * selected. A plain position can be given a name, shown with the pin and in
 * the preview on Discord. Give it a key per position: a new one starts
 * without the name and the outcome of the last.
 */
export function ShareActions({
    position,
    defaultName,
    nameEditable,
    currentZoom,
    onMeasureFrom,
}: {
    position: Omit<SharedPosition, "name" | "zoom">;
    defaultName: string;
    /** A plain position (not a station, a marker...) can be named */
    nameEditable: boolean;
    currentZoom: () => number | null;
    onMeasureFrom: () => void;
}) {
    const [name, setName] = useState(defaultName);
    const [outcome, setOutcome] = useState<Outcome>(null);
    const [link, setLink] = useState("");
    const manualRef = useRef<HTMLInputElement>(null);

    useEffect(() => {
        if (outcome === "manual") manualRef.current?.select();
        if (outcome !== "copied") return;
        const timer = window.setTimeout(() => setOutcome(null), 2500);
        return () => window.clearTimeout(timer);
    }, [outcome]);

    async function share() {
        const url = mapLink({ ...position, name, zoom: currentZoom() });
        setLink(url);
        // On a phone, its own share menu (Discord is in it)
        const touch = window.matchMedia("(pointer: coarse)").matches;
        if (touch && typeof navigator.share === "function") {
            try {
                await navigator.share({ url });
                setOutcome("shared");
                return;
            } catch (err) {
                // Closed by the player: nothing to say
                if (err instanceof DOMException && err.name === "AbortError") {
                    return;
                }
            }
        }
        try {
            // Missing on a page served in plain HTTP
            if (!navigator.clipboard) throw new Error("no clipboard");
            await navigator.clipboard.writeText(url);
            setOutcome("copied");
        } catch {
            setOutcome("manual");
        }
    }

    return (
        <div className="map-share">
            {nameEditable && (
                <label className="map-share-name">
                    Nom (facultatif)
                    <input
                        type="text"
                        maxLength={NAME_MAX}
                        placeholder="Ma base, un portail…"
                        value={name}
                        onChange={(e) => {
                            setName(e.target.value);
                            setOutcome(null);
                        }}
                    />
                </label>
            )}
            <div className="map-editor-actions">
                <button
                    type="button"
                    className="button"
                    onClick={() => void share()}
                >
                    {outcome === "copied" ? "✓ Lien copié" : "Copier le lien"}
                </button>
                <button
                    type="button"
                    className="button button-quiet"
                    onClick={onMeasureFrom}
                >
                    Mesurer d'ici
                </button>
            </div>
            {outcome === "shared" && <p className="map-hint">Lien partagé.</p>}
            {outcome === "manual" && (
                <label className="map-share-name">
                    Copiez le lien :
                    <input
                        ref={manualRef}
                        type="text"
                        readOnly
                        value={link}
                        onFocus={(e) => e.target.select()}
                    />
                </label>
            )}
        </div>
    );
}

/** The distance measured so far, and what to do with the points. */
export function MeasureCard({
    points,
    dimension,
    onUndo,
    onClose,
}: {
    points: [number, number][];
    dimension: string;
    onUndo: () => void;
    onClose: () => void;
}) {
    const total = pathLength(points);
    const first = points[0];
    const last = points[points.length - 1];

    return (
        <div className="map-float map-card map-measure" aria-live="polite">
            <div className="map-card-header">
                <div className="map-card-title">
                    <h3>Mesure de distance</h3>
                    <p className="map-selection-kind">À vol d'oiseau</p>
                </div>
                <button
                    type="button"
                    className="map-close"
                    aria-label="Arrêter la mesure"
                    title="Arrêter la mesure (Échap)"
                    onClick={onClose}
                >
                    ×
                </button>
            </div>

            {points.length < 2 ? (
                <p className="map-hint">
                    {points.length === 0
                        ? "Cliquez sur la carte pour placer le point de départ."
                        : "Cliquez sur la carte pour placer le point d'arrivée."}
                </p>
            ) : (
                <>
                    <p className="map-measure-total">{formatBlocks(total)}</p>
                    {points.length > 2 && (
                        <p>
                            Du départ à l'arrivée :{" "}
                            {formatBlocks(pathLength([first, last]))}
                        </p>
                    )}
                    <p>
                        ΔX {formatDelta(last[0] - first[0])} · ΔZ{" "}
                        {formatDelta(last[1] - first[1])}
                    </p>
                    {dimension === "overworld" && (
                        <p className="map-hint">
                            ≈ {formatBlocks(total / 8)} par le Nether
                        </p>
                    )}
                    {dimension === "nether" && (
                        <p className="map-hint">
                            ≈ {formatBlocks(total * 8)} dans l'Overworld
                        </p>
                    )}
                    <p className="map-hint">
                        Chaque clic ajoute un point au trajet.
                    </p>
                </>
            )}

            {points.length > 0 && (
                <div className="map-editor-actions">
                    <button
                        type="button"
                        className="button button-quiet"
                        onClick={onUndo}
                    >
                        Retirer le dernier point
                    </button>
                </div>
            )}
        </div>
    );
}
