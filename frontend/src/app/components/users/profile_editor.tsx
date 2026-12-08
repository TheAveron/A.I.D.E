import axios from "axios";
import { useState, type FormEvent } from "react";

import { getErrorMessage } from "../../utils/apierror";
import type { UserType } from "../../types/users";

// Same rules as backend/app/schemas/user.py (MC_USERNAME_PATTERN, BIO_MAX_LENGTH)
const MC_USERNAME_PATTERN = "[A-Za-z0-9_]{3,16}";
const BIO_MAX = 1000;

/** The logged-in player's declared Minecraft name and presentation. */
export default function ProfileEditor({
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
            setMessage("✅ Profil enregistré");
            onSaved();
        } catch (error: unknown) {
            setMessage(`❌ ${getErrorMessage(error)}`);
        } finally {
            setSaving(false);
        }
    };

    return (
        <div className="snippet-container">
            <h2>Mon profil public</h2>
            <form onSubmit={onSubmit}>
                <div className="modal-field">
                    <label htmlFor="profile-mc-username">
                        Pseudo Minecraft
                    </label>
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
                        {bio.length} / {BIO_MAX} caractères, visible par tous
                        les joueurs connectés.
                    </small>
                </div>
                <button type="submit" className="button" disabled={saving}>
                    {saving ? "Enregistrement..." : "Enregistrer"}
                </button>
            </form>
            {message && <p role="status">{message}</p>}
        </div>
    );
}
