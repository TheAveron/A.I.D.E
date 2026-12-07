import type { NotificationType } from "./notifications";
import type { OfferTypeLiteral } from "./offers";

export interface DashboardOffer {
    offer_id: number;
    offer_type: OfferTypeLiteral;
    item_description: string;
    quantity: number;
    price_per_unit: number;
    currency_name: string | null;
    expires_at: string | null;
    updated_at: string;
    expiring_soon: boolean;
}

export interface DashboardType {
    soon_hours: number;
    open_offers: DashboardOffer[];
    accepted_offers: DashboardOffer[];
    pending_join_requests: number | null;
    unread_notifications: number;
    notifications: NotificationType[];
    train_count: number;
    trains: { train_id: number; display_name: string }[];
}
