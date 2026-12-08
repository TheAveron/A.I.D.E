import axios from "axios";
import { useCallback, useState } from "react";

import { getErrorMessage } from "../../utils/apierror";
import { useApiGet } from "../../utils/useapiget";
import type {
    OfferWatchCreate,
    OfferWatchType,
} from "../../types/offerwatches";

/** The logged-in player's offer alerts, with adding and removing. */
export function useOfferWatches() {
    const { data, loading, error, refresh } = useApiGet<OfferWatchType[]>(
        "/offer_watches",
        "Impossible de charger vos alertes",
    );
    const [actionError, setActionError] = useState("");

    const add = useCallback(
        async (body: OfferWatchCreate) => {
            setActionError("");
            try {
                await axios.post("/offer_watches", body);
                refresh();
                return true;
            } catch (err) {
                setActionError(getErrorMessage(err));
                return false;
            }
        },
        [refresh],
    );

    const remove = useCallback(
        async (id: number) => {
            setActionError("");
            try {
                await axios.delete(`/offer_watches/${id}`);
                refresh();
            } catch (err) {
                setActionError(getErrorMessage(err));
            }
        },
        [refresh],
    );

    return {
        watches: data ?? [],
        loading,
        error,
        actionError,
        add,
        remove,
    };
}
