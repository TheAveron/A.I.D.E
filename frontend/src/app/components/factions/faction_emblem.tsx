import { normalizeHex, readableOn } from "../../utils/mapcolors";

/**
 * A faction's badge: its emblem image on a light background of its own (an
 * <img> does not follow the theme), framed in the faction's colour; without
 * an image, its initial on its colour. Decorative: the name is always next
 * to it.
 */
export default function FactionEmblem({
    name,
    color,
    emblemUrl,
    size = "small",
}: {
    name: string;
    color: string | null;
    emblemUrl: string | null;
    size?: "small" | "large";
}) {
    const hex = color ? normalizeHex(color) : null;
    // With an image, the colour only frames it (the image keeps its own
    // light background); without one, it fills the badge.
    const style = !hex
        ? undefined
        : emblemUrl
          ? { borderColor: hex }
          : { borderColor: hex, background: hex, color: readableOn(hex) };
    const classes = ["faction-emblem", `faction-emblem-${size}`];
    if (emblemUrl) classes.push("has-image");
    return (
        <span
            className={classes.join(" ")}
            style={style}
            aria-hidden="true"
        >
            {emblemUrl ? (
                <img src={emblemUrl} alt="" loading="lazy" decoding="async" />
            ) : (
                (name.trim()[0] ?? "?").toUpperCase()
            )}
        </span>
    );
}
