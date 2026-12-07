import type { OfferTypeLiteral } from "./offers";

export interface OfferWatchType {
    watch_id: number;
    keyword: string;
    offer_type: OfferTypeLiteral | null;
    currency_name: string | null;
    created_at: string;
}

export interface OfferWatchCreate {
    keyword: string;
    offer_type: OfferTypeLiteral | null;
    currency_name: string | null;
}
