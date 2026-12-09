import axios from "axios";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { applyAuthHeader } from "../../utils/authheader";
import { useAuth } from "../../utils/authcontext";
import { getErrorMessage } from "../../utils/apierror";
import type { AuthType } from "../../types/hooks";

import logo from "../../../assets/images/CC_logo.png";
import "../../../assets/css/pages/login.css";

const USERNAME_MAX = 50; // USERNAME_MAX_LENGTH in backend/app/schemas/user.py

interface SignupInfo {
    discord_username: string;
    suggested_username: string;
}

/**
 * Creating an account with Discord: the backend checked the Discord account
 * (a member of the server, linked to no account) and left a signed cookie;
 * the player only picks a name. The account has no password.
 */
export default function DiscordSignup() {
    const { setToken } = useAuth();
    const navigate = useNavigate();
    const [info, setInfo] = useState<SignupInfo | null>(null);
    const [expired, setExpired] = useState(false);
    const [username, setUsername] = useState("");
    const [busy, setBusy] = useState(false);
    const [message, setMessage] = useState("");

    useEffect(() => {
        let alive = true;
        axios
            .get<SignupInfo>("/auth/discord/signup")
            .then((res) => {
                if (!alive) return;
                setInfo(res.data);
                setUsername(res.data.suggested_username);
            })
            .catch(() => {
                if (alive) setExpired(true);
            });
        return () => {
            alive = false;
        };
    }, []);

    const submit = async (event: FormEvent) => {
        event.preventDefault();
        if (!username.trim()) {
            setMessage("Choisissez un nom d'utilisateur.");
            return;
        }
        setBusy(true);
        setMessage("");
        try {
            const res = await axios.post<AuthType>("/auth/discord/signup", {
                username,
            });
            applyAuthHeader(res.data.access_token);
            setToken(res.data.access_token);
            navigate("/", { replace: true });
        } catch (err) {
            if (axios.isAxiosError(err) && err.response?.status === 401) {
                setExpired(true);
            } else {
                setMessage(getErrorMessage(err));
            }
            setBusy(false);
        }
    };

    return (
        <div className="content">
            <section id="register">
                <form className="App" onSubmit={submit}>
                    <div className="imgcontainer">
                        <img
                            src={logo}
                            style={{
                                maxWidth: "20vw",
                                maxHeight: "20vh",
                                borderRadius: "100%",
                            }}
                            alt="Avatar"
                            className="avatar"
                        />
                    </div>
                    <div className="container">
                        <h1 className="discord-signup-title">
                            Créer un compte avec Discord
                        </h1>
                        {expired ? (
                            <>
                                <p
                                    role="alert"
                                    className="discord-signup-error"
                                >
                                    La demande a expiré (15 minutes) ou ne
                                    venait pas de ce site.
                                </p>
                                <div className="form-end">
                                    <a
                                        className="button"
                                        href="/auth/discord/login"
                                    >
                                        Recommencer avec Discord
                                    </a>
                                    <Link to="/login">
                                        Retour à la connexion
                                    </Link>
                                </div>
                            </>
                        ) : !info ? (
                            <p role="status">Chargement...</p>
                        ) : (
                            <>
                                <p>
                                    Compte Discord{" "}
                                    <b>{info.discord_username}</b>. Votre compte
                                    du site n'aura pas de mot de passe : vous
                                    vous connecterez avec Discord. Vous pourrez
                                    en définir un plus tard dans Paramètres.
                                </p>
                                {message && (
                                    <p
                                        role="alert"
                                        className="discord-signup-error"
                                    >
                                        {message}
                                    </p>
                                )}
                                <label htmlFor="discord-signup-username">
                                    <b>Nom d'utilisateur sur le site</b>
                                </label>
                                <input
                                    id="discord-signup-username"
                                    type="text"
                                    autoComplete="username"
                                    required
                                    maxLength={USERNAME_MAX}
                                    value={username}
                                    onChange={(e) =>
                                        setUsername(e.target.value)
                                    }
                                    placeholder="Entrez un nom"
                                />
                                <div className="form-end">
                                    <button
                                        type="submit"
                                        className="button"
                                        disabled={busy}
                                    >
                                        {busy
                                            ? "Création..."
                                            : "Créer mon compte"}
                                    </button>
                                    <Link to="/login">Annuler</Link>
                                </div>
                            </>
                        )}
                    </div>
                </form>
            </section>
        </div>
    );
}
