import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import MarkdownTable from "../common/markdown_table";
import {
    decodeMarkdownHref,
    isSafeExternalHref,
    isSafeInternalHref,
} from "../../utils/safe_markdown_link";

// Players write announcements: only http(s) and in-site links survive, and
// images (which would load whatever address they are given) are left out.
const components: Components = {
    table: MarkdownTable,
    img: () => null,
    a: ({ href, children }) => {
        const target = href ? decodeMarkdownHref(href) : null;
        if (target && isSafeExternalHref(target)) {
            return (
                <a href={target} target="_blank" rel="noopener noreferrer">
                    {children}
                </a>
            );
        }
        if (target && isSafeInternalHref(target)) {
            return <a href={target}>{children}</a>;
        }
        return <span>{children}</span>;
    },
};

/** The Markdown text of an announcement. */
export default function AnnouncementText({ content }: { content: string }) {
    return (
        <div className="announcement-text">
            <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
                {content}
            </ReactMarkdown>
        </div>
    );
}
