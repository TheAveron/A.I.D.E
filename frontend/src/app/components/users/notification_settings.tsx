import { useNotificationSettings } from "../../hooks/users/notification_settings";
import type { NotificationSetting } from "../../types/preferences";

/**
 * Each kind of notification, switched on or off one by one: on the site, and
 * as a private message of the Discord bot (linked accounts only).
 */
export default function NotificationSettingsPanel() {
    const { settings, loading, error, busy, saveError, change } =
        useNotificationSettings();

    const groups = new Map<string, NotificationSetting[]>();
    for (const s of settings?.settings ?? []) {
        groups.set(s.group, [...(groups.get(s.group) ?? []), s]);
    }
    const linked = settings?.discord_linked ?? false;

    return (
        <div className="snippet-container notification-settings">
            <h2>Notifications</h2>
            {error ? (
                <p role="alert">{error}</p>
            ) : loading || !settings ? (
                <p>Chargement...</p>
            ) : (
                <>
                    <p className="admin-note">
                        Choisissez ce que vous recevez sur le site et en message
                        privé du bot Discord. La commande{" "}
                        <code>/notification</code> du serveur Discord fait la
                        même chose.
                        {!linked &&
                            " Les messages privés demandent un compte Discord lié (carte « Compte Discord »)."}
                    </p>
                    {saveError && <p role="alert">{saveError}</p>}
                    {[...groups].map(([group, rows]) => (
                        <div className="table-container" key={group}>
                            <table>
                                <caption>{group}</caption>
                                <thead>
                                    <tr>
                                        <th scope="col">Notification</th>
                                        <th scope="col">Sur le site</th>
                                        <th scope="col">MP Discord</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {rows.map((row) => (
                                        <tr key={row.kind}>
                                            <th scope="row">{row.label}</th>
                                            {row.optional ? (
                                                <>
                                                    <td>
                                                        <input
                                                            type="checkbox"
                                                            aria-label={`${row.label} : sur le site`}
                                                            checked={row.site}
                                                            disabled={
                                                                busy !== null
                                                            }
                                                            onChange={(e) =>
                                                                void change(
                                                                    row.kind,
                                                                    "site",
                                                                    e.target
                                                                        .checked,
                                                                )
                                                            }
                                                        />
                                                    </td>
                                                    <td>
                                                        {linked ||
                                                        row.discord ? (
                                                            <input
                                                                type="checkbox"
                                                                aria-label={`${row.label} : en message privé Discord`}
                                                                checked={
                                                                    row.discord
                                                                }
                                                                disabled={
                                                                    busy !==
                                                                    null
                                                                }
                                                                onChange={(e) =>
                                                                    void change(
                                                                        row.kind,
                                                                        "discord",
                                                                        e.target
                                                                            .checked,
                                                                    )
                                                                }
                                                            />
                                                        ) : (
                                                            <span
                                                                className="notification-fixed"
                                                                role="img"
                                                                aria-label="Compte Discord non lié"
                                                                title="Compte Discord non lié"
                                                            >
                                                                —
                                                            </span>
                                                        )}
                                                    </td>
                                                </>
                                            ) : (
                                                <>
                                                    <td className="notification-fixed">
                                                        Toujours
                                                    </td>
                                                    <td className="notification-fixed">
                                                        Jamais
                                                    </td>
                                                </>
                                            )}
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    ))}
                    {groups.has("Sécurité") && (
                        <small>
                            Les avis de sécurité arrivent toujours sur le site
                            et jamais sur Discord : quelqu&apos;un qui prendrait
                            votre compte Discord ne doit pas les voir.
                        </small>
                    )}
                </>
            )}
        </div>
    );
}
