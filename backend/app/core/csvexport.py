"""CSV downloads of data a user may already see (transactions, offer history).

The files are made for a French Excel, which reads a CSV with its regional
settings: ";" between cells and "," before decimals. LibreOffice and Google
Sheets read them too.

Cells come partly from players (item descriptions, notes, names): a spreadsheet
would run one starting with "=" as a formula ("CSV injection"). Such text is
prefixed with an apostrophe, which spreadsheets show as plain text.
"""

import csv
import io
from collections.abc import Iterable, Iterator
from datetime import datetime
from typing import Any, Optional
from urllib.parse import quote

from fastapi.responses import StreamingResponse

# Characters that make a spreadsheet read a cell as a formula (OWASP list)
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r", "\n")


def safe_cell(value: Any) -> Any:
    """A value written as is, except text a spreadsheet could take as a formula."""
    if isinstance(value, str) and value.startswith(_FORMULA_START):
        return "'" + value
    return value


def decimal_cell(value: Any) -> str:
    """A number with a decimal comma ("12,50"), as a French spreadsheet reads it."""
    return "" if value is None else str(value).replace(".", ",")


def utc_cell(value: Optional[datetime]) -> str:
    """A stored (naive UTC) datetime as a date spreadsheets recognise."""
    return value.strftime("%Y-%m-%d %H:%M:%S") if value else ""


def _lines(header: list[str], rows: Iterable[Iterable[Any]]) -> Iterator[str]:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")

    def flush() -> str:
        text = buffer.getvalue()
        buffer.seek(0)
        buffer.truncate()
        return text

    # Byte order mark: Excel then reads the file as UTF-8 (accents)
    yield "﻿"
    writer.writerow(header)
    yield flush()
    for row in rows:
        writer.writerow([safe_cell(cell) for cell in row])
        yield flush()


def csv_response(
    filename: str, header: list[str], rows: Iterable[Iterable[Any]]
) -> StreamingResponse:
    """A CSV attachment, written row by row."""
    return StreamingResponse(
        _lines(header, rows),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"{filename}\"; filename*=UTF-8''{quote(filename)}"
            ),
            # Personal data: no copy in a shared cache
            "Cache-Control": "no-store",
        },
    )
