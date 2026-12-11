import axios from "axios";
import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router";

import { useAuth } from "../../utils/authcontext";
import { getErrorMessage } from "../../utils/apierror";
import { SEARCH_GROUPS, matchPages } from "../../utils/search";
import type { SearchResults } from "../../types/search";

const MIN_LENGTH = 2;

/** Whether the key press happens while the person is typing somewhere. */
function typingInField(target: EventTarget | null): boolean {
    const el = target as HTMLElement | null;
    if (!el) return false;
    return (
        el.isContentEditable ||
        ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName)
    );
}

/**
 * The search of the whole site: a button in the header, and Ctrl+K (or "/")
 * from anywhere, open a native modal <dialog>. Arrow keys move through the
 * results, Enter opens the first one, Esc closes.
 */
export default function SearchDialog() {
    const { token } = useAuth();
    const ref = useRef<HTMLDialogElement>(null);
    const inputRef = useRef<HTMLInputElement>(null);
    const titleId = useId();
    const [open, setOpen] = useState(false);
    const [query, setQuery] = useState("");
    const [response, setResponse] = useState<SearchResults | null>(null);
    const [error, setError] = useState("");

    const text = query.trim();
    const searching = text.length >= MIN_LENGTH;

    // Ctrl+K / Cmd+K anywhere, "/" when not typing in a field
    useEffect(() => {
        const onKey = (event: KeyboardEvent) => {
            const shortcut =
                (event.ctrlKey || event.metaKey) &&
                event.key.toLowerCase() === "k";
            const slash =
                event.key === "/" &&
                !event.ctrlKey &&
                !event.metaKey &&
                !event.altKey &&
                !typingInField(event.target);
            if (shortcut || slash) {
                event.preventDefault();
                setOpen(true);
            }
        };
        document.addEventListener("keydown", onKey);
        return () => document.removeEventListener("keydown", onKey);
    }, []);

    useEffect(() => {
        const dialog = ref.current;
        if (open && dialog && !dialog.open) {
            dialog.showModal();
            inputRef.current?.focus();
        } else if (!open && dialog?.open) {
            dialog.close();
        }
    }, [open]);

    // Ask the server once typing pauses; an answer that comes back late for
    // an older text is dropped
    useEffect(() => {
        if (!open || !searching) return;
        const controller = new AbortController();
        const timer = setTimeout(() => {
            axios
                .get<SearchResults>("/search", {
                    params: { q: text },
                    signal: controller.signal,
                })
                .then((res) => {
                    setResponse(res.data);
                    setError("");
                })
                .catch((err: unknown) => {
                    if (axios.isCancel(err)) return;
                    setError(getErrorMessage(err));
                });
        }, 250);
        return () => {
            clearTimeout(timer);
            controller.abort();
        };
    }, [open, searching, text, token]);

    const current = searching && response?.query === text ? response : null;
    const pages = searching ? matchPages(text, !!token) : [];
    const groups = [
        ...(pages.length ? [["Pages", pages] as const] : []),
        ...SEARCH_GROUPS.flatMap(([key, label]) =>
            current && current[key].length
                ? [[label, current[key]] as const]
                : [],
        ),
    ];
    const empty = searching && !error && current !== null && groups.length === 0;

    const move = (step: 1 | -1) => {
        const focusable = Array.from(
            ref.current?.querySelectorAll<HTMLElement>(
                "input[type=search], .search-results a",
            ) ?? [],
        );
        const index = focusable.indexOf(document.activeElement as HTMLElement);
        focusable[
            Math.min(Math.max(index + step, 0), focusable.length - 1)
        ]?.focus();
    };

    return (
        <>
            <button
                type="button"
                className="link nav-search"
                aria-haspopup="dialog"
                aria-keyshortcuts="Control+K"
                onClick={() => setOpen(true)}
            >
                <svg
                    className="nav-icon"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden="true"
                >
                    <circle cx="11" cy="11" r="7" />
                    <path d="m20 20-3.5-3.5" />
                </svg>
                <span className="nav-label">Rechercher</span>
            </button>
            {typeof document !== "undefined" &&
                createPortal(
                    <dialog
                        ref={ref}
                        className="form-dialog search-dialog"
                        aria-labelledby={titleId}
                        // React 19 does not know the attribute yet: lowercase on purpose
                        {...{ closedby: "any" }}
                        onClose={() => setOpen(false)}
                        onKeyDown={(e) => {
                            if (e.key === "ArrowDown") {
                                e.preventDefault();
                                move(1);
                            } else if (e.key === "ArrowUp") {
                                e.preventDefault();
                                move(-1);
                            }
                        }}
                    >
                        {open && (
                            <>
                                <div className="form-dialog-header">
                                    <h1 id={titleId}>Rechercher</h1>
                                    <button
                                        type="button"
                                        className="form-dialog-close"
                                        aria-label="Fermer"
                                        onClick={() => setOpen(false)}
                                    >
                                        ×
                                    </button>
                                </div>
                                <form
                                    className="search-form"
                                    role="search"
                                    onSubmit={(e) => {
                                        e.preventDefault();
                                        ref.current
                                            ?.querySelector<HTMLElement>(
                                                ".search-results a",
                                            )
                                            ?.click();
                                    }}
                                >
                                    <input
                                        ref={inputRef}
                                        type="search"
                                        aria-label="Rechercher sur le site"
                                        placeholder="Faction, joueur, gare, lieu, ligne, train, document..."
                                        autoComplete="off"
                                        maxLength={50}
                                        value={query}
                                        onChange={(e) =>
                                            setQuery(e.target.value)
                                        }
                                    />
                                </form>
                                <div
                                    className="search-results"
                                    onClick={(e) => {
                                        if (
                                            (e.target as HTMLElement).closest(
                                                "a",
                                            )
                                        )
                                            setOpen(false);
                                    }}
                                >
                                    <p
                                        className="search-status"
                                        role="status"
                                        aria-live="polite"
                                    >
                                        {!searching
                                            ? `Tapez au moins ${MIN_LENGTH} caractères.`
                                            : empty
                                              ? "Aucun résultat."
                                              : ""}
                                    </p>
                                    {error && <p role="alert">{error}</p>}
                                    {groups.map(([label, hits]) => (
                                        <div
                                            key={label}
                                            className="search-group"
                                            role="group"
                                            aria-label={label}
                                        >
                                            <h2>{label}</h2>
                                            <ul>
                                                {hits.map((hit) => (
                                                    <li key={hit.link}>
                                                        <Link to={hit.link}>
                                                            {hit.title}
                                                            {hit.subtitle && (
                                                                <small>
                                                                    {" "}
                                                                    {
                                                                        hit.subtitle
                                                                    }
                                                                </small>
                                                            )}
                                                        </Link>
                                                        {hit.map_link &&
                                                            hit.map_link !==
                                                                hit.link && (
                                                                <Link
                                                                    className="search-map-link"
                                                                    to={
                                                                        hit.map_link
                                                                    }
                                                                    aria-label={`Voir ${hit.title} sur la carte`}
                                                                >
                                                                    Carte
                                                                </Link>
                                                            )}
                                                    </li>
                                                ))}
                                            </ul>
                                        </div>
                                    ))}
                                </div>
                            </>
                        )}
                    </dialog>,
                    document.body,
                )}
        </>
    );
}
