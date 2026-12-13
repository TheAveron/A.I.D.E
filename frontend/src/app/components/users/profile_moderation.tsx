import axios from "axios";
import { useState } from "react";

import { getErrorMessage } from "../../utils/apierror";

/**
 * For the community's moderators, on somebody else's page: clear the
 * Minecraft name and the presentation (recorded in the audit trail, the
 * player is told).
 */
export default function ClearProfileButton({
    userId,
    username,
    onCleared,
}: {
    userId: number;
    username: string;
    onCleared: () => void;
}) {
    const [message, setMessage] = useState("");

    const clear = async () => {
        if (
            !window.confirm(
                `Effacer le pseudo Minecraft et la présentation de ${username} ?`,
            )
        ) {
            return;
        }
        setMessage("");
        try {
            await axios.delete(`/admin/users/${userId}/profile`);
            setMessage("✅ Profil effacé");
            onCleared();
        } catch (err) {
            setMessage(`❌ ${getErrorMessage(err)}`);
        }
    };

    return (
        <>
            <button
                type="button"
                className="button button-quiet button-danger"
                onClick={clear}
            >
                Effacer le profil
            </button>
            {message && <span role="status">{message}</span>}
        </>
    );
}
