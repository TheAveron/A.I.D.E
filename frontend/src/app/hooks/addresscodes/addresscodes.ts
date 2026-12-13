import { useMemo } from "react";
import { useApiGet } from "../../utils/useapiget";
import { usePublicGet } from "../network/map";
import type {
    AddressCodeRequestType,
    AddressCodeType,
    AddressPlaceType,
} from "../../types/addresscodes";

/** The registry (public); with `retired`, the retired codes too. */
export function useAddressCodes(retired = false) {
    const { data, loading, error, refresh } = usePublicGet<AddressCodeType[]>(
        retired ? "/address-codes?include_retired=true" : "/address-codes",
        "Impossible de charger le registre des codes d'adresse",
    );
    return { codes: data ?? [], loading, error, refresh };
}

/** What the user asked for, and what was asked for the places they manage. */
export function useMyAddressRequests(enabled = true) {
    const { data, loading, error, refresh } = useApiGet<
        AddressCodeRequestType[]
    >(
        enabled ? "/address-codes/requests/mine" : null,
        "Impossible de charger vos demandes",
    );
    return { requests: data ?? [], loading, error, refresh };
}

/** Admins: the requests waiting for an answer. */
export function usePendingAddressRequests(enabled: boolean) {
    const { data, loading, error, refresh } = useApiGet<
        AddressCodeRequestType[]
    >(
        enabled ? "/address-codes/requests" : null,
        "Impossible de charger les demandes",
    );
    return { requests: data ?? [], loading, error, refresh };
}

/** Admins: the territories and projects a code may point at. */
export function useAddressPlaces() {
    const { data, error } = useApiGet<AddressPlaceType[]>(
        "/address-codes/places",
        "Impossible de charger les territoires",
    );
    return { places: data ?? [], error };
}

/** The codes in use that a player (their own territories and projects) or
 *  a faction holds: where goods bought on the market may be delivered.
 *  Nothing is fetched while `enabled` is false. */
export function useDeliveryCodes(
    userId: number | null | undefined,
    factionId: number | null | undefined,
    enabled = true,
) {
    const { data, loading } = usePublicGet<AddressCodeType[]>(
        enabled ? "/address-codes" : null,
        "Impossible de charger les codes d'adresse",
    );
    const codes = useMemo(
        () =>
            (data ?? []).filter(
                (c) =>
                    (userId != null && c.owner_user_id === userId) ||
                    (factionId != null && c.owner_faction_id === factionId),
            ),
        [data, userId, factionId],
    );
    return { codes, loading };
}
