export interface AnnouncementType {
    announcement_id: number;
    // null: for the whole server
    faction_id: number | null;
    title: string;
    content: string;
    pinned: boolean;
    ends_at: string | null;
    author_user_id: number | null;
    author_name: string | null;
    created_at: string;
    updated_at: string;
}
