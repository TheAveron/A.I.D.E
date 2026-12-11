"""Health check for the uptime monitor: the site answers and reaches its database."""

import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..database import get_db

logger = logging.getLogger("aide")

router = APIRouter(tags=["Health"])


# HEAD too: without it, a HEAD /health fell to main.py's catch-all HEAD
# route, which answers 200 whatever the state of the database.
@router.api_route("/health", methods=["GET", "HEAD"])
def health(db: Session = Depends(get_db)):
    """200 when the database answers, 503 otherwise.

    The monitor (HetrixTools) only saw the home page, which is served without
    the database: an outage of PostgreSQL went unnoticed.
    """
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.exception("Health check: the database does not answer")
        return JSONResponse(status_code=503, content={"detail": "Database unavailable"})
    return {"status": "ok"}
