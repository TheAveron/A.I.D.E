import PageHeader from "../../components/common/page_header";
import { LeaveFactionButton } from "../../components/factions/leavefaction";
import ChangePassword from "../../components/users/change_password";
import DiscordAccount from "../../components/users/discord_account";
import FollowsPanel from "../../components/users/follows_panel";
import LogoutAll from "../../components/users/logout_all";
import NotificationSettingsPanel from "../../components/users/notification_settings";
import PreferencesPanel from "../../components/users/preferences_panel";
import ProfileEditor from "../../components/users/profile_editor";
import { useMe } from "../../hooks/users/me";

/** The account's settings: public profile, preferences, security, faction. */
export default function SettingsPage() {
    const { user, error, refresh } = useMe();

    if (error) {
        return (
            <div className="information-container">
                <p role="alert">{error}</p>
            </div>
        );
    }
    // Not on a refresh after saving: the cards would be remounted and lose
    // their confirmation message
    if (!user) {
        return (
            <div className="information-container">
                <p>Chargement...</p>
            </div>
        );
    }

    return (
        <div className="information-container settings-page">
            <PageHeader
                section={{ id: "compte", label: "Mon compte" }}
                title="Paramètres"
                description="Votre profil public, vos préférences et la sécurité du compte."
            />
            {/* Two columns: the account on the left, what is followed and the
                long list of notifications on the right (one column on a phone) */}
            <div className="settings-column">
                <ProfileEditor user={user} onSaved={refresh} />
                <PreferencesPanel />
                {/* Created with Discord: the first password is set below, with Discord */}
                {user.has_password !== false && <ChangePassword />}
                <DiscordAccount />
                <LogoutAll />
                <LeaveFactionButton />
            </div>
            <div className="settings-column">
                <FollowsPanel />
                <NotificationSettingsPanel />
            </div>
        </div>
    );
}
