export interface AnnouncementType {
    announcement_id: number;
    // null: for the whole server
    faction_id: number | null;
    title: string;
    content: string;
    pinned: boolean;
    /** A faction's announcement readable by all, sent to its followers */
    is_public: boolean;
    ends_at: string | null;
    author_user_id: number | null;
    author_name: string | null;
    created_at: string;
    updated_at: string;
}
