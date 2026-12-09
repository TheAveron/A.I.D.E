import { Link, useParams } from "react-router";
import DocuLoader from "../../utils/doc_loader";
import { useMe } from "../../hooks/users/me";

/** A document written by a faction of the current server. */
export default function FactionDocumentPage() {
    const { factionid, docname } = useParams();
    const { user } = useMe();

    if (!factionid || !docname) {
        return <p>Document introuvable.</p>;
    }

    // The text is public; its history is for the faction's members
    const isMember = user?.faction_id?.toString() === factionid;

    return (
        <DocuLoader
            url={`/documents/faction/${encodeURIComponent(factionid)}/${encodeURIComponent(docname)}`}
            linkBase={`/faction/${encodeURIComponent(factionid)}/documents/`}
            withTitle
            actions={
                isMember && (
                    <Link
                        className="button button-quiet"
                        to={`/faction/${encodeURIComponent(factionid)}/documents/${encodeURIComponent(docname)}/historique`}
                    >
                        Historique
                    </Link>
                )
            }
        />
    );
}
