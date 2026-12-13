import EventCard from "../../components/events/event_card";
import EventForm, { type Organiser } from "../../components/events/event_form";
import FormDialog from "../../components/common/form_dialog";
import PageHeader from "../../components/common/page_header";
import { useEvents } from "../../hooks/events/events";
import { useFaction } from "../../hooks/factions/faction";
import { useRole } from "../../hooks/factions/role";
import { useMe } from "../../hooks/users/me";
import { eventState } from "../../utils/events";
import { isLeaderRole } from "../../utils/roles";
import { can } from "../../utils/permissions";

/** Server and faction events: coming ones first, the last 30 days below. */
export default function Events() {
    const { events, loading, error, refresh } = useEvents();
    const { user } = useMe();
    const { role } = useRole(user?.role_id ?? null);
    const factionId = user?.faction_id ?? null;
    const { faction } = useFaction(factionId !== null ? String(factionId) : null);

    // Same rule as the API (crud/announcement.check_can_manage)
    const isMember = factionId !== null && role?.faction_id === factionId;
    const organisers: Organiser[] = [];
    if (can(user, "manage_announcements")) organisers.push({ factionId: null, label: "Le serveur" });
    if (isMember && (isLeaderRole(role) || role?.manage_announcements)) {
        organisers.push({
            factionId,
            label: faction ? `Ma faction (${faction.name})` : "Ma faction",
        });
    }

    const coming = events.filter((e) => {
        const state = eventState(e);
        return state === "upcoming" || state === "running";
    });
    const older = events.filter((e) => !coming.includes(e)).reverse();

    return (
        <div className="information-container events-page">
            <PageHeader
                title="Événements"
                description="Les rendez-vous du serveur et des factions. Ils sont aussi annoncés sur Discord."
                actions={
                    organisers.length > 0 && (
                        <FormDialog
                            label="Créer un événement"
                            title="Nouvel événement"
                        >
                            {(close) => (
                                <EventForm
                                    event={null}
                                    organisers={organisers}
                                    onSaved={() => {
                                        close();
                                        refresh();
                                    }}
                                />
                            )}
                        </FormDialog>
                    )
                }
            />
            {error && <p role="alert">{error}</p>}
            {!loading && !error && coming.length === 0 && (
                <p className="events-empty">Aucun événement prévu pour le moment.</p>
            )}
            <div className="events-list">
                {coming.map((event) => (
                    <EventCard key={event.event_id} event={event} onChange={refresh} />
                ))}
            </div>
            {older.length > 0 && (
                <details className="events-older">
                    <summary>Passés et annulés ({older.length})</summary>
                    <div className="events-list">
                        {older.map((event) => (
                            <EventCard
                                key={event.event_id}
                                event={event}
                                onChange={refresh}
                            />
                        ))}
                    </div>
                </details>
            )}
        </div>
    );
}
