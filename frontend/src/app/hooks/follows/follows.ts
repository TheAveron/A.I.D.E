import axios from "axios";
import { useCallback, useState } from "react";

import { getErrorMessage } from "../../utils/apierror";
import { useApiGet } from "../../utils/useapiget";
import type {
    FollowState,
    FollowTarget,
    FollowType,
} from "../../types/follows";

const path = (target: FollowTarget, key: string) =>
    `/follows/${target}/${encodeURIComponent(key)}`;

/** Whether the logged-in player follows one line, station or faction. */
export function useFollow(target: FollowTarget, key: string | null) {
    const { data, loading, refresh } = useApiGet<FollowState>(
        key ? path(target, key) : null,
        "Impossible de savoir si vous suivez cette page",
    );
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");

    const toggle = useCallback(async () => {
        if (!key || !data) return;
        setBusy(true);
        setError("");
        try {
            if (data.following) await axios.delete(path(target, key));
            else await axios.put(path(target, key));
            refresh();
        } catch (err) {
            setError(getErrorMessage(err));
        } finally {
            setBusy(false);
        }
    }, [target, key, data, refresh]);

    return {
        following: data?.following ?? false,
        ready: !loading && data !== null,
        busy,
        error,
        toggle,
    };
}

/** Everything the logged-in player follows, with unfollowing. */
export function useFollows() {
    const { data, loading, error, refresh } = useApiGet<FollowType[]>(
        "/follows",
        "Impossible de charger vos suivis",
    );
    const [actionError, setActionError] = useState("");

    const remove = useCallback(
        async (follow: FollowType) => {
            setActionError("");
            try {
                await axios.delete(path(follow.target, follow.key));
                refresh();
            } catch (err) {
                setActionError(getErrorMessage(err));
            }
        },
        [refresh],
    );

    return { follows: data ?? [], loading, error, actionError, remove };
}
