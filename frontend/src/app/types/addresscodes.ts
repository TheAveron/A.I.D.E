export type AddressPlaceKind = "territory" | "project";

/** A code of the package address registry: every address of its holder
 *  starts with it ("06-*"). */
export interface AddressCodeType {
    code_id: number;
    code: string;
    /** Who holds it now (what was saved if its place is gone) */
    holder: string | null;
    place_kind: AddressPlaceKind | null;
    place_label: string | null;
    /** Its territory or project was deleted: the code stays reserved */
    place_lost: boolean;
    map_name: string | null;
    territory_id: number | null;
    marker_id: number | null;
    faction_id: number | null;
    owner_faction_id: number | null;
    owner_user_id: number | null;
    holder_name: string | null;
    note: string | null;
    /** Retired: no longer used, still reserved until an admin frees it */
    retired_at: string | null;
    updated_at: string;
}

export type AddressRequestStatus =
    | "PENDING"
    | "ACCEPTED"
    | "REFUSED"
    | "CANCELLED";

export interface AddressCodeRequestType {
    request_id: number;
    territory_id: number | null;
    marker_id: number | null;
    place_kind: AddressPlaceKind;
    place_label: string | null;
    map_name: string | null;
    holder: string | null;
    requested_by_name: string | null;
    message: string | null;
    status: AddressRequestStatus;
    reason: string | null;
    code_value: string | null;
    created_at: string;
    decided_at: string | null;
}

/** A territory or project an admin may point a code at */
export interface AddressPlaceType {
    kind: AddressPlaceKind;
    id: number;
    label: string;
    holder: string | null;
    map_name: string;
}
