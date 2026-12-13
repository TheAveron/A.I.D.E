import { useState, type ReactNode } from "react";

/**
 * A player's Discord profile picture, served by the site itself (never
 * Discord's CDN). Without one (no linked Discord account, refused, or the
 * image cannot be loaded), `fallback` is shown instead.
 *
 * The picture sits next to the player's name: it is decorative (empty alt).
 */
export default function UserAvatar({
    url,
    size,
    fallback = null,
    className,
}: {
    url?: string | null;
    size: "small" | "large";
    fallback?: ReactNode;
    className?: string;
}) {
    // The address whose image failed: a new address is tried again
    const [failed, setFailed] = useState<string | null>(null);
    if (!url || failed === url) return <>{fallback}</>;
    const classes = ["user-avatar", `user-avatar-${size}`, className]
        .filter(Boolean)
        .join(" ");
    return (
        <img
            className={classes}
            src={url}
            alt=""
            width={size === "large" ? 64 : 24}
            height={size === "large" ? 64 : 24}
            loading="lazy"
            decoding="async"
            onError={() => setFailed(url)}
        />
    );
}
