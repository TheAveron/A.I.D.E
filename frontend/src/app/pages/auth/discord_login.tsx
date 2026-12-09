import axios from "axios";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";

import { applyAuthHeader } from "../../utils/authheader";
import { useAuth } from "../../utils/authcontext";
import { getErrorMessage } from "../../utils/apierror";
import type { AuthType } from "../../types/hooks";

/**
 * Back from Discord: the backend put a one-time code in the fragment of the
 * address (never sent to a server). Trade it for a session, then go home.
 */
export default function DiscordLogin() {
    const { setToken } = useAuth();
    const navigate = useNavigate();
    // Read once, before the address is cleaned up
    const [code] = useState(() =>
        typeof window === "undefined"
            ? null
            : new URLSearchParams(window.location.hash.slice(1)).get("code"),
    );
    const [message, setMessage] = useState(
        code
            ? "Connexion en cours..."
            : "Ce lien de connexion n'est pas valide.",
    );
    const done = useRef(false);

    useEffect(() => {
        // Once, even in React's development double run: the code works once
        if (done.current) return;
        done.current = true;
        // Out of the address bar and of the history at once
        window.history.replaceState(null, "", window.location.pathname);
        if (!code) return;
        axios
            .post<AuthType>("/auth/discord/exchange", { code })
            .then((res) => {
                applyAuthHeader(res.data.access_token);
                setToken(res.data.access_token);
                navigate("/", { replace: true });
            })
            .catch((err) => setMessage(`❌ ${getErrorMessage(err)}`));
    }, [code, navigate, setToken]);

    return (
        <div className="information-container">
            <div className="snippet-container">
                <h1>Connexion avec Discord</h1>
                <p role="status">{message}</p>
                <Link to="/login">Retour à la connexion</Link>
            </div>
        </div>
    );
}
