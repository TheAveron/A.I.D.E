import { Link } from "react-router";

export interface PageTab {
    /** Address of the tab, e.g. "/faction/2/membres". */
    to: string;
    label: string;
}

/**
 * Tabs inside a page (the parts of a faction...), each with its own address
 * so that it can be shared or reloaded. The current one is the one whose
 * address is `current`.
 */
export default function PageTabs({
    label,
    tabs,
    current,
}: {
    /** What the tabs are, for screen readers ("Parties de la faction"). */
    label: string;
    tabs: PageTab[];
    current: string;
}) {
    return (
        <nav className="page-tabs" aria-label={label}>
            <ul>
                {tabs.map((tab) => (
                    <li key={tab.to}>
                        <Link
                            to={tab.to}
                            aria-current={tab.to === current ? "page" : undefined}
                        >
                            {tab.label}
                        </Link>
                    </li>
                ))}
            </ul>
        </nav>
    );
}
