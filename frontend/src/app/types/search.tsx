export interface SearchHit {
    title: string;
    subtitle: string | null;
    link: string;
    /** The map opened on it, for what has a place (stations, places). */
    map_link?: string | null;
}

export interface SearchResults {
    query: string;
    factions: SearchHit[];
    players: SearchHit[];
    stations: SearchHit[];
    lines: SearchHit[];
    trains: SearchHit[];
    schematics: SearchHit[];
    documents: SearchHit[];
    /** Points of interest and territories: their link opens the map. */
    places: SearchHit[];
}
