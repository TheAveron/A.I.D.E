import { useEffect } from "react";

import PageHeader from "../../components/common/page_header";
import { RELEASES, useUnseenRelease, type Release } from "../../utils/changelog";
import { formatDate } from "../../utils/dates";

/** The groups of changes of a release. */
function ReleaseBody({ release }: { release: Release }) {
    return (
        <div className="release-groups">
            {release.groups.map((group) => (
                <div key={group.title} className="release-group">
                    <h3>{group.title}</h3>
                    <ul>
                        {group.items.map((item) => (
                            <li key={item}>{item}</li>
                        ))}
                    </ul>
                </div>
            ))}
        </div>
    );
}

/** Version and day of a release. */
function ReleaseMeta({ release }: { release: Release }) {
    return (
        <>
            <span className="release-version">Version {release.version}</span>
            <time className="release-date" dateTime={release.date}>
                {/* Noon: the same day in every time zone */}
                {formatDate(`${release.date}T12:00:00`)}
            </time>
        </>
    );
}

/**
 * What changed on the site and the bot, for the players: the latest release
 * in full, the earlier ones folded. Opening the page clears the menu badge.
 */
export default function News() {
    const { markSeen } = useUnseenRelease();
    useEffect(markSeen, [markSeen]);

    const [latest, ...earlier] = RELEASES;

    return (
        <div className="information-container news-page">
            <PageHeader
                title="Nouveautés"
                description="Ce qui a changé sur le site et sur le bot Discord, version après version."
            />

            <article className="release-card release-latest">
                <div className="release-header">
                    <p className="release-meta">
                        <ReleaseMeta release={latest} />
                        <span className="release-badge">Dernière version</span>
                    </p>
                    <h2>{latest.summary}</h2>
                </div>
                <ReleaseBody release={latest} />
            </article>

            {earlier.length > 0 && (
                <div className="release-earlier">
                    <h2>Versions précédentes</h2>
                    {earlier.map((release) => (
                        <details key={release.version} className="release-card">
                            <summary>
                                <span className="release-meta">
                                    <ReleaseMeta release={release} />
                                </span>
                                <span className="release-summary">
                                    {release.summary}
                                </span>
                            </summary>
                            <ReleaseBody release={release} />
                        </details>
                    ))}
                </div>
            )}
        </div>
    );
}
