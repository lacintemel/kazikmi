"""Serve the mobile web export and the real API on the same loopback origin."""

from pathlib import Path

from starlette.applications import Starlette
from starlette.responses import FileResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from api.app import app as backend

web = Path(__file__).resolve().parent / "dist/web"


async def home(request):
    return FileResponse(web / "index.html")


app = Starlette(
    routes=[
        Route("/", home),
        Mount("/assets", app=StaticFiles(directory=web / "assets")),
        Mount("/_expo", app=StaticFiles(directory=web / "_expo")),
        Mount("/", app=backend),
    ],
)
