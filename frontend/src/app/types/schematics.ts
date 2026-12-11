export interface SchematicVersionType {
    number: number;
    original_name: string;
    size_bytes: number;
    sha256: string;
    size_x: number;
    size_y: number;
    size_z: number;
    // Blocks that are not air
    block_count: number;
    data_version: number | null;
    comment: string | null;
    uploaded_by_user_id: number | null;
    uploaded_by_name: string | null;
    // Uploaded from Discord by someone without an account (yet)
    uploaded_by_discord_only: boolean;
    uploaded_at: string;
    // Checked against the railway standards by a train admin
    compliant: boolean;
    compliant_at: string | null;
}

/** A card of the gallery. */
export interface SchematicSummaryType {
    schematic_id: number;
    title: string;
    tags: string[];
    author_user_id: number | null;
    author_name: string | null;
    // The author is on the Discord server but has no site account (yet)
    author_discord_only: boolean;
    // Where it was published: its title, description and tags change there
    origin: "site" | "discord";
    // Its forum post was deleted on Discord: only admins see it
    hidden: boolean;
    has_preview: boolean;
    created_at: string;
    updated_at: string;
    version_count: number;
    current: SchematicVersionType | null;
}

export interface SchematicType extends SchematicSummaryType {
    description: string | null;
    // Newest first
    versions: SchematicVersionType[];
    can_edit: boolean;
    // False for a schematic published on Discord: edited on its post
    can_edit_text: boolean;
    can_review: boolean;
    /** Its post in the schematics forum of the Discord server */
    discord_thread_url?: string | null;
}

/** One kind of block of a version: "minecraft:iron_block" x 64. */
export interface MaterialType {
    name: string;
    count: number;
}

export interface TagCountType {
    tag: string;
    count: number;
}

export interface SchematicFilters {
    q?: string;
    tags?: string[];
    compliantOnly?: boolean;
    authorUserId?: number;
    // Admins: the schematics hidden because their post was deleted
    hidden?: boolean;
}
