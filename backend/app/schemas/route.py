from typing import Optional

from pydantic import BaseModel

from ..misc import LineStatus, StationDimension, TrainService


class RouteStationOut(BaseModel):
    station_id: int
    name: str
    dimension: StationDimension


class RouteStepOut(BaseModel):
    """One stretch ridden on a line; the next step is a change of train."""

    line_code: str
    line_name: Optional[str] = None
    line_color: Optional[str] = None
    service: TrainService
    from_station: RouteStationOut
    to_station: RouteStationOut
    stops: int
    distance: float
    # Set when the line is disrupted, under works or closed right now
    line_status: Optional[LineStatus] = None
    line_message: Optional[str] = None


class RouteOut(BaseModel):
    from_station: RouteStationOut
    to_station: RouteStationOut
    # False when no combination of lines links the two stations
    found: bool
    transfers: int = 0
    stops: int = 0
    distance: float = 0.0
    steps: list[RouteStepOut] = []
