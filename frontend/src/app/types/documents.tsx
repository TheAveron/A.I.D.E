export interface DocumentSummaryType {
    doc_name: string;
    title: string;
}

/** How a version of a faction document came to be. */
export type DocumentAction = "created" | "edited" | "restored" | "imported";

export interface DocumentVersionSummary {
    number: number;
    action: DocumentAction;
    /** For a restore: the version brought back. */
    restored_from: number | null;
    title: string;
    /** null: written before the history existed, or outside the site. */
    author_name: string | null;
    created_at: string;
}

export interface DocumentVersion extends DocumentVersionSummary {
    content: string;
}

export interface DocumentHistory {
    doc_name: string;
    title: string;
    /** Newest first: the first one is the current text. */
    versions: DocumentVersionSummary[];
}

export interface DiffLine {
    op: "equal" | "delete" | "insert";
    text: string;
}

export interface VersionDiff {
    number: number;
    /** The version compared with (null: the first version, all new). */
    against: number | null;
    lines: DiffLine[];
}

export interface DeletedDocument {
    document_id: number;
    doc_name: string;
    title: string;
    deleted_at: string | null;
    deleted_by_name: string | null;
}
