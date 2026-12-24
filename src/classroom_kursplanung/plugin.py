"""Kursplanung mit Kursansichten, Dashboard, Kursraum-Abgleich und eigenen Assets."""

from pathlib import Path

from fastapi.responses import FileResponse

from classroom_frontend.classroom_ansichten import register_ansichten

from . import dashboard, overview
from .kursraum_sync import synchronisation

STATIC = Path(__file__).parent / "static"


def register(app, host) -> None:
    host.menue["course"] = overview.BASIS
    host.ansichtsarten["course"] = (overview.seite, dashboard.detail_html)
    host.lebensdauer.append(synchronisation)
    register_ansichten(app, "course")

    @app.get("/classroom-kurs.css", include_in_schema=False)
    async def _kurs_css():
        return FileResponse(STATIC / "classroom-kurs.css", media_type="text/css")

    @app.get("/classroom-kurs.js", include_in_schema=False)
    async def _kurs_js():
        return FileResponse(STATIC / "classroom-kurs.js", media_type="text/javascript")
