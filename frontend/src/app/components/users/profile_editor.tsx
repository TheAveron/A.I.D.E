import axios from "axios";
import { useState, type FormEvent } from "react";

import FormDialog from "../common/form_dialog";
import { getErrorMessage } from "../../utils/apierror";
import type { UserType } from "../../types/users";

// Same rules as backend/app/schemas/user.py (MC_USERNAME_PATTERN, BIO_MAX_LENGTH)
const MC_USERNAME_PATTERN = "[A-Za-z0-9_]{3,16}";
const BIO_MAX = 1000;

/** The form, in a dialog: mounted on opening, so it starts from `user`. */
function ProfileForm({
    user,
    onSaved,
}: {
    user: UserType;
    onSaved: () => void;
}) {
    const [mcUsername, setMcUsername] = useState(user.mc_username ?? "");
    const [bio, setBio] = useState(user.bio ?? "");
    const [saving, setSaving] = useState(false);
    const [message, setMessage] = useState("");

    const onSubmit = async (event: FormEvent) => {
        event.preventDefault();
        setSaving(true);
        setMessage("");
        try {
            await axios.patch("/users/me/profile", {
                mc_username: mcUsername.trim(),
                bio: bio.trim(),
            });
            onSaved();
        } catch (error: unknown) {
            setMessage(`❌ ${getErrorMessage(error)}`);
        } finally {
            setSaving(false);
        }
    };

    return (
        <form onSubmit={onSubmit}>
            <div className="modal-field">
                <label htmlFor="profile-mc-username">Pseudo Minecraft</label>
                <input
                    id="profile-mc-username"
                    type="text"
                    autoComplete="off"
                    pattern={MC_USERNAME_PATTERN}
                    title="3 à 16 lettres, chiffres ou _"
                    maxLength={16}
                    value={mcUsername}
                    onChange={(e) => setMcUsername(e.target.value)}
                />
                <small>
                    Déclaratif : le site ne le vérifie pas auprès du jeu.
                    Laisser vide pour ne pas l&apos;afficher.
                </small>
            </div>
            <div className="modal-field">
                <label htmlFor="profile-bio">Présentation</label>
                <textarea
                    id="profile-bio"
                    rows={5}
                    maxLength={BIO_MAX}
                    value={bio}
                    onChange={(e) => setBio(e.target.value)}
                />
                <small>
                    {bio.length} / {BIO_MAX} caractères, visible par tous les
                    joueurs connectés.
                </small>
            </div>
            <button type="submit" className="button" disabled={saving}>
                {saving ? "Enregistrement..." : "Enregistrer"}
            </button>
            {message && <p role="status">{message}</p>}
        </form>
    );
}

/**
 * The logged-in player's declared Minecraft name and presentation, as other
 * players see them; the form opens behind a button.
 */
export default function ProfileEditor({
    user,
    onSaved,
}: {
    user: UserType;
    onSaved: () => void;
}) {
    const [saved, setSaved] = useState(false);

    return (
        <div className="snippet-container settings-summary">
            <h2>Mon profil public</h2>
            <dl>
                <dt>Pseudo Minecraft</dt>
                <dd>{user.mc_username || <em>Non renseigné</em>}</dd>
                <dt>Présentation</dt>
                <dd className="settings-bio">
                    {user.bio || <em>Aucune présentation</em>}
                </dd>
            </dl>
            <div className="settings-actions">
                <FormDialog
                    label="Modifier le profil"
                    title="Mon profil public"
                    buttonClassName="button button-quiet"
                >
                    {(close) => (
                        <ProfileForm
                            user={user}
                            onSaved={() => {
                                close();
                                setSaved(true);
                                onSaved();
                            }}
                        />
                    )}
                </FormDialog>
                {saved && <p role="status">✅ Profil enregistré</p>}
            </div>
        </div>
    );
}
