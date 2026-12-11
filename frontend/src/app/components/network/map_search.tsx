import { useId, useState } from "react";

/** A thing of the map that a search found. */
export interface MapSearchHit {
    key: string;
    title: string;
    /** What it is: "Gare", "Territoire", the kind of point... */
    kind: string;
    /** Brings it on screen and opens its card. */
    pick: () => void;
}

const MAX_HITS = 8;

/**
 * The search of the map: a field always in view, since finding a place is
 * what most visitors come for. The list under it shows what the map holds
 * (stations, points of interest, territories, players online), Enter opens
 * the first one, Escape empties the field.
 */
export default function MapSearch({
    find,
}: {
    find: (text: string) => MapSearchHit[];
}) {
    const [text, setText] = useState("");
    const listId = useId();
    const wanted = text.trim();
    const hits = wanted.length > 0 ? find(wanted).slice(0, MAX_HITS) : [];

    function pick(hit: MapSearchHit) {
        hit.pick();
        setText("");
    }

    return (
        <form
            className="map-search"
            role="search"
            onSubmit={(e) => {
                e.preventDefault();
                if (hits.length > 0) pick(hits[0]);
            }}
            onKeyDown={(e) => {
                if (e.key === "Escape") setText("");
            }}
        >
            <input
                type="search"
                placeholder="Chercher une gare, un lieu..."
                aria-label="Chercher sur la carte"
                aria-controls={listId}
                autoComplete="off"
                maxLength={60}
                value={text}
                onChange={(e) => setText(e.target.value)}
            />
            {wanted.length > 0 && (
                <ul id={listId} className="map-search-results">
                    {hits.length === 0 ? (
                        <li className="map-search-empty" role="status">
                            Rien de ce nom sur cette carte.
                        </li>
                    ) : (
                        hits.map((hit) => (
                            <li key={hit.key}>
                                <button type="button" onClick={() => pick(hit)}>
                                    {hit.title}
                                    <small>{hit.kind}</small>
                                </button>
                            </li>
                        ))
                    )}
                </ul>
            )}
        </form>
    );
}
