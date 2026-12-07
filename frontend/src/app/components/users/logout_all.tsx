import axios from "axios";
import { useState } from "react";

import { useAuth } from "../../utils/authcontext";
import { getErrorMessage } from "../../utils/apierror";

/** Sign the account out of every device, this one included. */
export default function LogoutAll() {
    const { logout } = useAuth();
    const [loading, setLoading] = useState(false);
    const [message, setMessage] = useState("");

    const onClick = async () => {
        setLoading(true);
        setMessage("");
        try {
            await axios.post("/auth/logout-all");
            logout();
        } catch (error: unknown) {
            setMessage(`❌ ${getErrorMessage(error)}`);
            setLoading(false);
        }
    };

    return (
        <div className="snippet-container">
            <h2>Sessions</h2>
            <p>
                Déconnecte ce compte de tous les appareils, celui-ci compris.
                Utile si vous avez oublié de vous déconnecter ailleurs.
            </p>
            <button
                type="button"
                className="button"
                onClick={onClick}
                disabled={loading}
            >
                {loading ? "Déconnexion..." : "Se déconnecter partout"}
            </button>
            {message && <p role="status">{message}</p>}
        </div>
    );
}
