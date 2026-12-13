import axios from "axios";
import { useId, useState, type FormEvent } from "react";
import { useLocation } from "react-router";

import FormDialog from "../common/form_dialog";
import UserAvatar from "../common/user_avatar";
import { useDiscordLink } from "../../hooks/discord/discord";
import { useMe } from "../../hooks/users/me";
import { usePreferences } from "../../hooks/users/preferences";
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
    const id = useId();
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
            <label htmlFor={`${id}-password`}>Mot de passe du site</label>
            <input
                id={`${id}-password`}
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
            />
            {message && <p role="alert">{message}</p>}
            <div className="toolbar">
                <button type="submit" className="button" disabled={busy}>
                    {action}
                </button>
            </div>
        </form>
    );
}

const PASSWORD_MIN = 8; // PASSWORD_MIN_LENGTH in backend/app/schemas/user.py
const PASSWORD_MAX = 40; // as the registration form

/** First password of an account created with Discord: Discord confirms it. */
function NewPasswordForm() {
    const id = useId();
    const [next, setNext] = useState("");
    const [confirm, setConfirm] = useState("");
    const [busy, setBusy] = useState(false);
    const [message, setMessage] = useState("");

    const submit = async (event: FormEvent) => {
        event.preventDefault();
        if (next.length < PASSWORD_MIN || next.length > PASSWORD_MAX) {
            setMessage(
                `❌ Le mot de passe doit faire entre ${PASSWORD_MIN} et ${PASSWORD_MAX} caractères`,
            );
            return;
        }
        if (next !== confirm) {
            setMessage("❌ Les mots de passe ne correspondent pas");
            return;
        }
        setBusy(true);
        setMessage("");
        try {
            const res = await axios.post<{ url: string }>(
                "/auth/discord/password",
                { new_password: next },
            );
            // Off to Discord: the password is set when the same account
            // comes back
            window.location.assign(res.data.url);
        } catch (err) {
            setMessage(`❌ ${getErrorMessage(err)}`);
            setBusy(false);
        }
    };

    return (
        <form onSubmit={submit}>
            <p>
                Discord vous demandera de confirmer : c'est le compte Discord
                lié qui valide ce mot de passe.
            </p>
            <label htmlFor={`${id}-new`}>Nouveau mot de passe</label>
            <input
                id={`${id}-new`}
                type="password"
                autoComplete="new-password"
                required
                value={next}
                onChange={(e) => setNext(e.target.value)}
            />
            <label htmlFor={`${id}-confirm`}>Confirmation</label>
            <input
                id={`${id}-confirm`}
                type="password"
                autoComplete="new-password"
                required
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
            />
            {message && <p role="alert">{message}</p>}
            <div className="toolbar">
                <button type="submit" className="button" disabled={busy}>
                    Continuer sur Discord
                </button>
            </div>
        </form>
    );
}

/**
 * The Discord profile picture on the site (profile, header): shown unless
 * the player refuses it. Refused, the site deletes the image it kept.
 */
function AvatarChoice() {
    const { preferences, saving, saveError, save } = usePreferences();
    const { user, refresh } = useMe();
    if (!preferences) return null;

    const change = async (hide: boolean) => {
        if (await save({ hide_discord_avatar: hide })) refresh();
    };

    return (
        <div className="discord-avatar-choice">
            <UserAvatar url={user?.avatar_url} size="large" />
            <div>
                <label>
                    <input
                        type="checkbox"
                        checked={preferences.hide_discord_avatar}
                        disabled={saving}
                        onChange={(e) => void change(e.target.checked)}
                    />
                    Ne pas utiliser ma photo Discord
                </label>
                <p className="discord-avatar-help">
                    Sans cette case, votre photo de profil Discord s'affiche sur
                    votre page de joueur et dans le menu du site. Le site la
                    télécharge et l'affiche lui-même : votre navigateur et celui
                    des visiteurs ne contactent pas Discord.
                </p>
                {saveError && <p role="alert">{saveError}</p>}
            </div>
        </div>
    );
}

/** Settings: link the account to Discord (to log in with it), or unlink. */
export default function DiscordAccount() {
    const { link, error, refresh } = useDiscordLink();
    const location = useLocation();
    const result = discordResult(location.search);

    if (error || !link) return null;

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
            {link.linked && !link.has_password ? (
                <>
                    <p>
                        Votre compte a été créé avec le compte Discord{" "}
                        <b>{link.discord_username}</b> et n'a pas de mot de
                        passe : vous vous connectez avec Discord. Définissez un
                        mot de passe pour pouvoir vous connecter sans Discord
                        (et délier Discord si besoin).
                    </p>
                    {link.enabled && (
                        <FormDialog
                            label="Définir un mot de passe"
                            title="Définir un mot de passe"
                        >
                            <NewPasswordForm />
                        </FormDialog>
                    )}
                    <AvatarChoice />
                </>
            ) : link.linked ? (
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
                    <AvatarChoice />
                </>
            ) : !link.enabled ? (
                <p>
                    La liaison avec Discord est indisponible pour le moment :
                    elle exige une connexion sécurisée (HTTPS) et n'est pas
                    activée sur le site.
                </p>
            ) : (
                <>
                    <p>
                        Liez votre compte Discord pour vous connecter avec lui.
                        Le site ne reçoit que votre identifiant, votre pseudo et
                        votre photo de profil Discord (que vous pourrez choisir
                        de ne pas afficher).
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
