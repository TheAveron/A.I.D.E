"""Route planner over the railway network: public, read-only."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..crud import route as crud
from ..database import get_db
from ..misc import LineStatus
from ..schemas import RouteOut, RouteStationOut, RouteStepOut

router = APIRouter(prefix="/network", tags=["Network"])


@router.get("/route", response_model=RouteOut)
def plan_route(
    origin: int = Query(alias="from", description="Station id of the departure"),
    destination: int = Query(alias="to", description="Station id of the arrival"),
    db: Session = Depends(get_db),
):
    """Fewest transfers, then fewest stops, then shortest distance."""
    stations, lines = crud.load_network(db)
    for station_id in (origin, destination):
        if station_id not in stations:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Station not found")
    if origin == destination:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "Choose two different stations"
        )

    def ref(station_id: int) -> RouteStationOut:
        s = stations[station_id]
        return RouteStationOut(
            station_id=s.station_id, name=s.name, dimension=s.dimension
        )

    route = crud.plan_route(stations, lines, origin, destination)
    if route is None:
        return RouteOut(
            from_station=ref(origin), to_station=ref(destination), found=False
        )

    by_code = {line.code: line for line in lines}
    notices = crud.worst_notices(db)
    steps = []
    for leg in route.legs:
        line = by_code[leg.line_code]
        line_status, message = notices.get(leg.line_code, (None, None))
        steps.append(
            RouteStepOut(
                line_code=line.code,
                line_name=line.name,
                line_color=line.color,
                service=leg.service,
                from_station=ref(leg.from_station_id),
                to_station=ref(leg.to_station_id),
                stops=leg.stops,
                distance=round(leg.distance, 1),
                line_status=line_status,
                line_message=message,
            )
        )
    return RouteOut(
        from_station=ref(origin),
        to_station=ref(destination),
        found=True,
        transfers=route.transfers,
        stops=route.stops,
        distance=round(route.distance, 1),
        steps=steps,
    )
