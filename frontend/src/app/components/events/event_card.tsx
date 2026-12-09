import axios from "axios";
import { useState } from "react";
import { Link } from "react-router";

import AnnouncementText from "../announcements/announcement_text";
import FormDialog from "../common/form_dialog";
import EventForm from "./event_form";
import { getErrorMessage } from "../../utils/apierror";
import {
    DIMENSION_LABELS,
    eventDay,
    eventMapLink,
    eventState,
    eventWhen,
} from "../../utils/events";
import type { ServerEventType } from "../../types/events";

const STATE_LABELS = {
    running: "En cours",
    cancelled: "Annulé",
    past: "Terminé",
    upcoming: null,
} as const;

/** One event: date block, title, when, where, who, description, actions. */
export default function EventCard({
    event,
    onChange,
}: {
    event: ServerEventType;
    onChange: () => void;
}) {
    const [confirming, setConfirming] = useState(false);
    const [error, setError] = useState("");
    const state = eventState(event);
    const { day, month } = eventDay(event);
    const mapLink = eventMapLink(event);
    const badge = STATE_LABELS[state];
    const editable = event.can_manage && (state === "upcoming" || state === "running");

    const cancel = async () => {
        setError("");
        try {
            await axios.delete(`/events/${event.event_id}`);
            onChange();
        } catch (err) {
            setError(getErrorMessage(err));
        } finally {
            setConfirming(false);
        }
    };

    return (
        <article
            id={`evenement-${event.event_id}`}
            className={`event-card event-${state}`}
        >
            <div className="event-date" aria-hidden="true">
                <span className="event-date-day">{day}</span>
                <span className="event-date-month">{month}</span>
            </div>
            <div className="event-body">
                <h3>
                    {event.title}
                    {badge && <span className="event-badge">{badge}</span>}
                </h3>
                <p className="event-meta">
                    <span>{eventWhen(event)}</span>
                    <span>
                        {event.faction_id !== null ? (
                            <>
                                Organisé par{" "}
                                <Link to={`/faction/${event.faction_id}`}>
                                    {event.faction_name}
                                </Link>
                            </>
                        ) : (
                            "Événement du serveur"
                        )}
                    </span>
                    {(event.place || mapLink) && (
                        <span>
                            {event.place}
                            {mapLink && (
                                <>
                                    {event.place ? " · " : ""}
                                    <Link to={mapLink}>
                                        {DIMENSION_LABELS[event.dimension ?? "overworld"]}{" "}
                                        {event.x} / {event.z}, voir sur la carte
                                    </Link>
                                </>
                            )}
                        </span>
                    )}
                </p>
                {event.description && (
                    <AnnouncementText content={event.description} />
                )}
                {editable && (
                    <div className="event-actions">
                        <FormDialog
                            label="Modifier"
                            title="Modifier l'événement"
                            buttonClassName="button button-quiet"
                        >
                            {(close) => (
                                <EventForm
                                    event={event}
                                    organisers={[]}
                                    onSaved={() => {
                                        close();
                                        onChange();
                                    }}
                                />
                            )}
                        </FormDialog>
                        {confirming ? (
                            <>
                                <button
                                    type="button"
                                    className="button button-danger"
                                    onClick={() => void cancel()}
                                >
                                    Confirmer l&apos;annulation
                                </button>
                                <button
                                    type="button"
                                    className="button button-quiet"
                                    onClick={() => setConfirming(false)}
                                >
                                    Garder
                                </button>
                            </>
                        ) : (
                            <button
                                type="button"
                                className="button button-quiet"
                                onClick={() => setConfirming(true)}
                            >
                                Annuler l&apos;événement
                            </button>
                        )}
                    </div>
                )}
                {error && <p role="alert">{error}</p>}
            </div>
        </article>
    );
}
