export interface SearchHit {
    title: string;
    subtitle: string | null;
    link: string;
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
}
