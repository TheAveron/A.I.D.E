import axios from "axios";
import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import PageHeader from "../../components/common/page_header";
import MarkdownTable from "../../components/common/markdown_table";
import {
    useDocumentHistory,
    useDocumentVersion,
    useVersionDiff,
} from "../../hooks/documents/history";
import { useRole } from "../../hooks/factions/role";
import { useMe } from "../../hooks/users/me";
import { getErrorMessage } from "../../utils/apierror";
import { formatDateTime } from "../../utils/dates";
import { foldDiff, versionLabel } from "../../utils/document_history";
import type { DiffLine } from "../../types/documents";

const DIFF_MARK = { equal: " ", delete: "−", insert: "+" } as const;

function DiffView({ lines }: { lines: DiffLine[] }) {
    const [opened, setOpened] = useState<number[]>([]);
    const rows = foldDiff(lines);

    if (!lines.some((line) => line.op !== "equal")) {
        return <p className="empty-state">Aucune différence de texte.</p>;
    }

    return (
        <ol className="doc-diff" aria-label="Différences ligne à ligne">
            {rows.flatMap((row, i) => {
                if (row.kind === "skip" && !opened.includes(row.id)) {
                    return (
                        <li key={`skip-${row.id}`} className="doc-diff-skip">
                            <button
                                type="button"
                                className="button button-quiet"
                                onClick={() =>
                                    setOpened((ids) => [...ids, row.id])
                                }
                            >
                                Afficher {row.lines.length} lignes identiques
                            </button>
                        </li>
                    );
                }
                const shown = row.kind === "skip" ? row.lines : [row.line];
                return shown.map((line, j) => (
                    <li
                        key={`${i}-${j}`}
                        className={`doc-diff-line doc-diff-${line.op}`}
                    >
                        <span className="doc-diff-mark" aria-hidden="true">
                            {DIFF_MARK[line.op]}
                        </span>
                        {line.op === "insert" ? (
                            <ins className="doc-diff-text">
                                {line.text || " "}
                            </ins>
                        ) : line.op === "delete" ? (
                            <del className="doc-diff-text">
                                {line.text || " "}
                            </del>
                        ) : (
                            <span className="doc-diff-text">
                                {line.text || " "}
                            </span>
                        )}
                    </li>
                ));
            })}
        </ol>
    );
}

/**
 * The versions of a faction document, for its members: what each one
 * changed, its text, and (with manage_docs) putting it back.
 */
export default function DocumentHistoryPage() {
    const { factionid, docname } = useParams();
    const [params, setParams] = useSearchParams();
    const navigate = useNavigate();
    const { user, loading: userLoading } = useMe();
    const { role } = useRole(user?.role_id ?? null);

    const isMember = user?.faction_id?.toString() === factionid;
    const { history, loading, error, refresh } = useDocumentHistory(
        isMember ? factionid : undefined,
        docname,
    );
    const versions = history?.versions ?? [];
    const latest = versions[0]?.number ?? null;
    const asked = Number(params.get("v"));
    const selected = versions.find((v) => v.number === asked)?.number ?? latest;
    const view = params.get("vue") === "texte" ? "texte" : "diff";

    const { diff, error: diffError } = useVersionDiff(
        factionid,
        docname,
        isMember && view === "diff" ? selected : null,
    );
    const { version, error: versionError } = useDocumentVersion(
        factionid,
        docname,
        isMember && view === "texte" ? selected : null,
    );

    const [busy, setBusy] = useState(false);
    const [actionError, setActionError] = useState("");
    const [message, setMessage] = useState("");

    const canRestore =
        !!role?.manage_docs && role.faction_id === user?.faction_id && isMember;
    const docLink = `/faction/${factionid}/documents/${encodeURIComponent(docname ?? "")}`;

    const choose = (number: number, nextView = view) => {
        const next = new URLSearchParams();
        next.set("v", String(number));
        if (nextView === "texte") next.set("vue", "texte");
        setParams(next, { replace: true });
        setActionError("");
        setMessage("");
    };

    if (userLoading) return <p className="empty-state">Chargement…</p>;

    if (!isMember) {
        return (
            <div className="information-container">
                <div className="snippet-container">
                    <p>
                        L'historique d'un document est réservé aux membres de sa
                        faction.
                    </p>
                    <Link className="button button-quiet" to={docLink}>
                        Voir le document
                    </Link>
                </div>
            </div>
        );
    }

    const restore = async () => {
        if (!selected || !history) return;
        const target = versions.find((v) => v.number === selected);
        if (
            !window.confirm(
                `Remettre la version ${selected} (« ${target?.title} ») en place ? ` +
                    "Le texte actuel reste dans l'historique.",
            )
        )
            return;
        setBusy(true);
        setActionError("");
        try {
            const res = await axios.post<{ doc_name: string }>(
                `/documents/faction/${factionid}/${encodeURIComponent(history.doc_name)}/versions/${selected}/restore`,
            );
            setMessage(`Version ${selected} restaurée.`);
            if (res.data.doc_name !== history.doc_name) {
                // A restored title renames the document: follow it
                navigate(
                    `/faction/${factionid}/documents/${encodeURIComponent(res.data.doc_name)}/historique`,
                    { replace: true },
                );
                return;
            }
            setParams(new URLSearchParams(), { replace: true });
            refresh();
        } catch (err) {
            setActionError(getErrorMessage(err));
        } finally {
            setBusy(false);
        }
    };

    const current = versions.find((v) => v.number === selected);

    return (
        <div className="information-container doc-history-page">
            <PageHeader
                title={`Historique de « ${history?.title ?? docname} »`}
                description="Chaque enregistrement du document est conservé : voyez ce qu'il a changé, relisez-le ou remettez-le en place."
                actions={
                    <Link className="button button-quiet" to={docLink}>
                        Voir le document
                    </Link>
                }
            />

            <div className="snippet-container doc-history-list">
                <h2>Versions</h2>
                {error && <p role="alert">{error}</p>}
                {loading && !history ? (
                    <p>Chargement…</p>
                ) : (
                    <ul className="doc-versions">
                        {versions.map((v) => (
                            <li key={v.number}>
                                <button
                                    type="button"
                                    className="doc-version"
                                    aria-current={
                                        v.number === selected
                                            ? "true"
                                            : undefined
                                    }
                                    onClick={() => choose(v.number)}
                                >
                                    <span className="doc-version-top">
                                        <strong>v{v.number}</strong>
                                        <span>{versionLabel(v)}</span>
                                        {v.number === latest && (
                                            <span className="doc-version-current">
                                                Actuelle
                                            </span>
                                        )}
                                    </span>
                                    <small>
                                        {v.author_name ?? "Auteur inconnu"} ·{" "}
                                        {formatDateTime(v.created_at)}
                                    </small>
                                </button>
                            </li>
                        ))}
                    </ul>
                )}
            </div>

            <div className="snippet-container doc-history-view">
                {current && (
                    <>
                        <div className="doc-history-toolbar">
                            <h2>
                                Version {current.number}
                                {current.title !== history?.title && (
                                    <small> « {current.title} »</small>
                                )}
                            </h2>
                            <div
                                className="doc-history-switch"
                                role="group"
                                aria-label="Affichage"
                            >
                                <button
                                    type="button"
                                    className={
                                        view === "diff"
                                            ? "tag tag-active"
                                            : "tag"
                                    }
                                    aria-pressed={view === "diff"}
                                    onClick={() =>
                                        choose(current.number, "diff")
                                    }
                                >
                                    Changements
                                </button>
                                <button
                                    type="button"
                                    className={
                                        view === "texte"
                                            ? "tag tag-active"
                                            : "tag"
                                    }
                                    aria-pressed={view === "texte"}
                                    onClick={() =>
                                        choose(current.number, "texte")
                                    }
                                >
                                    Texte
                                </button>
                            </div>
                            {canRestore && current.number !== latest && (
                                <button
                                    type="button"
                                    className="button"
                                    disabled={busy}
                                    onClick={restore}
                                >
                                    {busy
                                        ? "Restauration…"
                                        : "Restaurer cette version"}
                                </button>
                            )}
                        </div>
                        <p className="doc-history-meta">
                            {versionLabel(current)} par{" "}
                            {current.author_name ?? "un auteur inconnu"}, le{" "}
                            {formatDateTime(current.created_at)}
                            {view === "diff" &&
                                (diff?.against
                                    ? ` · comparée à la version ${diff.against}`
                                    : diff
                                      ? " · première version"
                                      : "")}
                        </p>
                        {message && (
                            <p className="doc-history-success" role="status">
                                {message}
                            </p>
                        )}
                        {actionError && <p role="alert">{actionError}</p>}

                        {view === "diff" ? (
                            diffError ? (
                                <p role="alert">{diffError}</p>
                            ) : diff?.number === current.number ? (
                                <DiffView
                                    key={current.number}
                                    lines={diff.lines}
                                />
                            ) : (
                                <p>Chargement…</p>
                            )
                        ) : versionError ? (
                            <p role="alert">{versionError}</p>
                        ) : version?.number === current.number ? (
                            <div className="text-section doc-history-text">
                                <ReactMarkdown
                                    remarkPlugins={[remarkGfm]}
                                    components={{ table: MarkdownTable }}
                                >
                                    {`# ${version.title}\n\n${version.content}`}
                                </ReactMarkdown>
                            </div>
                        ) : (
                            <p>Chargement…</p>
                        )}
                    </>
                )}
            </div>
        </div>
    );
}
