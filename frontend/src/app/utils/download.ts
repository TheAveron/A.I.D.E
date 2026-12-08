import axios from "axios";

/** The file name the server gives in Content-Disposition, if any. */
export function fileNameOf(
    disposition: string | undefined,
    fallback: string,
): string {
    if (!disposition) return fallback;
    const encoded = /filename\*=utf-8''([^;]+)/i.exec(disposition);
    if (encoded) {
        try {
            return decodeURIComponent(encoded[1]);
        } catch {
            /* fall through */
        }
    }
    const plain = /filename="?([^";]+)"?/i.exec(disposition);
    return plain ? plain[1] : fallback;
}

/**
 * Save a file the API only gives to logged-in users: a plain link cannot send
 * the Authorization header, so it is fetched as a blob first.
 */
export async function downloadFile(url: string, fallbackName: string) {
    const res = await axios.get<Blob>(url, { responseType: "blob" });
    const name = fileNameOf(
        res.headers["content-disposition"] as string | undefined,
        fallbackName,
    );
    saveBlob(name, res.data);
}

/** Make the browser save `blob` as a file. */
export function saveBlob(fileName: string, blob: Blob) {
    const objectUrl = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = objectUrl;
    link.download = fileName;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
}
