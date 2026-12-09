import { usePreferences } from "../../hooks/users/preferences";
import type { ThemePreference } from "../../types/preferences";

const THEMES: [ThemePreference, string][] = [
    ["dark", "Sombre"],
    ["light", "Clair"],
    ["system", "Comme l'appareil"],
];

/** Theme of the logged-in account (notifications: notification_settings). */
export default function PreferencesPanel() {
    const { preferences, loading, error, saving, saveError, save } =
        usePreferences();

    return (
        <div className="snippet-container">
            <h2>Préférences</h2>
            {error ? (
                <p role="alert">{error}</p>
            ) : loading || !preferences ? (
                <p>Chargement...</p>
            ) : (
                <>
                    <div className="modal-field">
                        <label htmlFor="theme-preference">Thème</label>
                        <select
                            id="theme-preference"
                            value={preferences.theme}
                            disabled={saving}
                            onChange={(e) =>
                                void save({
                                    theme: e.target.value as ThemePreference,
                                })
                            }
                        >
                            {THEMES.map(([value, label]) => (
                                <option key={value} value={value}>
                                    {label}
                                </option>
                            ))}
                        </select>
                    </div>
                </>
            )}
            {saveError && <p role="alert">{saveError}</p>}
        </div>
    );
}
