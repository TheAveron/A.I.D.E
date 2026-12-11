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
