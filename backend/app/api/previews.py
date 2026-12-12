"""The images of link previews made by the site (app/previews/map_image.py).

Only a file already made is served: this address never makes one, whatever
the name asked for.
"""

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ..previews import map_image

router = APIRouter(tags=["Previews"])


# HEAD too: link crawlers may check an image (type, size) before fetching it,
# as the static files already allow
@router.api_route(
    "/apercus/carte/{name}.webp", methods=["GET", "HEAD"], include_in_schema=False
)
def map_preview_image(name: str):
    path = map_image.stored_image(name)
    if path is None:
        raise HTTPException(status_code=404, detail="Not found")
    # An image never changes once made
    return FileResponse(
        path,
        media_type="image/webp",
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )
