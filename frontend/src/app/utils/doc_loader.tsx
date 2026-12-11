import {
    Suspense,
    useEffect,
    useState,
    type MouseEvent,
    type ReactNode,
} from "react";

import ReactMarkdown, {
    defaultUrlTransform,
    type Components,
} from "react-markdown";
import { GoBackButton } from "../components/common/return";
import MarkdownTable from "../components/common/markdown_table";
import { usePageTitle } from "./pagetitle";
import remarkGfm from "remark-gfm";
import rehypeSlug from "rehype-slug";

import { Link as RouterLink, useLocation } from "react-router";
import {
    decodeMarkdownHref,
    getDocumentRoute,
    isSafeExternalHref,
    isSafeInternalHref,
    resolveRelativeDocumentLink,
} from "./safe_markdown_link";

type DocParams = {
    /** The API route of the document (it answers { title, content }). */
    url: string;
    /** The page route under which its "doc://" links are opened. */
    linkBase: string;
    /** Whether `content` lacks the "# title" heading, to put back. */
    withTitle?: boolean;
    /** Links shown above the text (a document's history...). */
    actions?: ReactNode;
};

function slugPreserveAccents(value: string) {
    return value
        .toLowerCase()
        .replace(/[^\w\s\-àâäéèêëîïôöùûüç]/g, "") // allow accented chars
        .replace(/\s+/g, "-");
}

/**
 * react-markdown empties the URLs of unknown protocols, "doc://" included:
 * keep those, the `a` component below turns them into in-app routes.
 */
function keepDocLinks(url: string) {
    return url.startsWith("doc://") ? url : defaultUrlTransform(url);
}

function DocuLoader({ url, linkBase, withTitle = false, actions }: DocParams) {
    const { pathname } = useLocation();
    const [retryKey, setRetryKey] = useState(0);
    // The answer remembers the request it belongs to: for another document
    // (or a retry) nothing is shown until its own answer arrives, with no
    // state reset at the start of the effect.
    const request = `${retryKey}|${withTitle}|${url}`;
    const [result, setResult] = useState<{
        request: string;
        content: string;
        title: string;
        error: string;
    } | null>(null);
    const current = result?.request === request ? result : null;
    const content = current?.content ?? "";
    const error = current?.error ?? "";
    usePageTitle(current?.title);

    useEffect(() => {
        const controller = new AbortController();
        const request = `${retryKey}|${withTitle}|${url}`;
        fetch(url, { signal: controller.signal })
            .then(async (response) => {
                if (!response.ok) throw new Error("Failed to load markdown");
                const doc = await response.json();
                // The tab's title: the document's, or its first heading
                const heading = /^#\s+(.+)$/m.exec(doc.content ?? "");
                setResult({
                    request,
                    title: withTitle ? doc.title : (heading?.[1].trim() ?? ""),
                    content: withTitle
                        ? `# ${doc.title}\n\n${doc.content}`
                        : doc.content,
                    error: "",
                });
            })
            .catch((err) => {
                if (err instanceof DOMException && err.name === "AbortError") {
                    return;
                }
                console.error(err);
                setResult({
                    request,
                    content: "",
                    title: "",
                    error: "Impossible de charger le document.",
                });
            });

        return () => controller.abort();
    }, [url, withTitle, retryKey]);

    const components: Components = {
        table: MarkdownTable,
        a: ({ href, children }) => {
            if (!href) return <span>{children}</span>;

            href = decodeMarkdownHref(href) ?? "";
            if (!href) return <span>{children}</span>;

            if (href.startsWith("doc://")) {
                const docName = href.replace("doc://", "");
                return (
                    <RouterLink to={getDocumentRoute(docName, linkBase)}>
                        {children}
                    </RouterLink>
                );
            }

            if (href.startsWith("#")) {
                return (
                    <a
                        href={href}
                        onClick={(e: MouseEvent<HTMLAnchorElement>) => {
                            e.preventDefault();
                            const target = document.getElementById(
                                href.slice(1),
                            );
                            if (target)
                                target.scrollIntoView({ behavior: "smooth" });
                        }}
                        target="_self"
                    >
                        {children}
                    </a>
                );
            }

            if (isSafeExternalHref(href)) {
                return (
                    <a href={href} target="_blank" rel="noopener noreferrer">
                        {children}
                    </a>
                );
            }

            if (isSafeInternalHref(href)) {
                return <a href={href}>{children}</a>;
            }

            // "../zones/spawn", "ursa": another document of the same section
            const relative = resolveRelativeDocumentLink(
                href,
                pathname,
                linkBase,
            );
            if (relative) {
                return <RouterLink to={relative}>{children}</RouterLink>;
            }

            return <span>{children}</span>;
        },
    };

    return (
        <Suspense fallback={<div>Page is Loading...</div>}>
            <GoBackButton />
            <section className="text-section" style={{ paddingBottom: "10vh" }}>
                {actions && <div className="doc-actions">{actions}</div>}
                {error ? (
                    <div>
                        <p>{error}</p>
                        <button
                            type="button"
                            className="button button-quiet"
                            onClick={() => setRetryKey((value) => value + 1)}
                        >
                            Réessayer
                        </button>
                    </div>
                ) : (
                    <ReactMarkdown
                        remarkPlugins={[remarkGfm]}
                        rehypePlugins={[
                            [rehypeSlug, { slug: slugPreserveAccents }],
                        ]}
                        components={components}
                        urlTransform={keepDocLinks}
                    >
                        {content || "# Loading..."}
                    </ReactMarkdown>
                )}
            </section>
        </Suspense>
    );
}

export default DocuLoader;
