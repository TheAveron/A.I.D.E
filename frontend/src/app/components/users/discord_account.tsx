import axios from "axios";
import { useState, type FormEvent } from "react";
import { useLocation } from "react-router";

import FormDialog from "../common/form_dialog";
import { useDiscordLink } from "../../hooks/discord/discord";
import { getErrorMessage } from "../../utils/apierror";
import { formatDate } from "../../utils/dates";
import { discordResult } from "../../utils/discordlogin";

/** The password again, then `send` (link or unlink). */
function PasswordForm({
    action,
    send,
}: {
    action: string;
    send: (password: string) => Promise<void>;
}) {
    const [password, setPassword] = useState("");
    const [busy, setBusy] = useState(false);
    const [message, setMessage] = useState("");

    const submit = async (event: FormEvent) => {
        event.preventDefault();
        setBusy(true);
        setMessage("");
        try {
            await send(password);
        } catch (err) {
            setMessage(`❌ ${getErrorMessage(err)}`);
            setBusy(false);
        }
    };

    return (
        <form onSubmit={submit}>
            <label>
                Mot de passe du site
                <input
                    type="password"
                    autoComplete="current-password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                />
            </label>
            {message && <p role="alert">{message}</p>}
            <div className="toolbar">
                <button type="submit" className="button" disabled={busy}>
                    {action}
                </button>
            </div>
        </form>
    );
}

/** Settings: link the account to Discord (to log in with it), or unlink. */
export default function DiscordAccount() {
    const { link, error, refresh } = useDiscordLink();
    const location = useLocation();
    const result = discordResult(location.search);

    if (error) return null;
    // Not offered by this site (no HTTPS, not set up): nothing to show
    if (!link || (!link.enabled && !link.linked)) return null;

    const start = async (password: string) => {
        const res = await axios.post<{ url: string }>("/auth/discord/link", {
            password,
        });
        // Off to Discord, which sends the browser back to the settings
        window.location.assign(res.data.url);
    };

    const unlink = async (password: string) => {
        await axios.post("/auth/discord/unlink", { password });
        refresh();
    };

    return (
        <div className="snippet-container">
            <h2>Compte Discord</h2>
            {result && (
                <p role={result.ok ? "status" : "alert"}>
                    {result.ok ? "✅" : "❌"} {result.text}
                </p>
            )}
            {link.linked ? (
                <>
                    <p>
                        Lié au compte Discord <b>{link.discord_username}</b>
                        {link.linked_at &&
                            ` depuis le ${formatDate(link.linked_at)}`}
                        . Vous pouvez vous connecter avec Discord, sans mot de
                        passe.
                    </p>
                    <FormDialog
                        label="Délier Discord"
                        title="Délier le compte Discord"
                        buttonClassName="button button-quiet"
                    >
                        <PasswordForm action="Délier" send={unlink} />
                    </FormDialog>
                </>
            ) : (
                <>
                    <p>
                        Liez votre compte Discord pour vous connecter avec lui.
                        Le site ne reçoit que votre identifiant et votre pseudo
                        Discord.
                    </p>
                    <FormDialog
                        label="Lier mon compte Discord"
                        title="Lier un compte Discord"
                    >
                        <PasswordForm
                            action="Continuer sur Discord"
                            send={start}
                        />
                    </FormDialog>
                </>
            )}
        </div>
    );
}
