"""Derlenmiş React panelini FastAPI üzerinden sunar (tek adresli yayın)."""

from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from starlette.routing import request_response

NO_CACHE_HEADER = "no-cache, no-store, must-revalidate"
IMMUTABLE_CACHE_HEADER = "public, max-age=31536000, immutable"
STATIC_CACHE_HEADER = "public, max-age=3600"


def _has_unsafe_segments(raw_path: str) -> bool:
    decoded = unquote(raw_path)
    if "\\" in decoded or "\x00" in decoded:
        return True
    return ".." in PurePosixPath(decoded).parts


def _cache_header(rel_path: str, target: Path, index_file: Path) -> str:
    if target == index_file:
        return NO_CACHE_HEADER
    if rel_path.startswith("assets/"):
        return IMMUTABLE_CACHE_HEADER
    return STATIC_CACHE_HEADER


def mount_panel(app: FastAPI, panel_dir: str) -> None:
    """`panel_dir` altındaki derlenmiş SPA dosyalarını `/` altında sunar.

    `/api/*` ve `/health` rotalarından sonra bağlanmalıdır; bilinmeyen `/api/*`
    istekleri için JSON 404 korunur.
    """
    root = Path(panel_dir).resolve()
    index_file = root / "index.html"
    if not root.is_dir() or not index_file.is_file():
        raise RuntimeError(f"Panel klasörü veya index.html bulunamadı: {index_file}")

    async def serve_panel(request: Request) -> Response:
        path = request.url.path
        if path == "/api" or path.startswith("/api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        if request.method not in ("GET", "HEAD"):
            return JSONResponse({"detail": "Method Not Allowed"}, status_code=405)

        rel_path = path.lstrip("/")
        if _has_unsafe_segments(rel_path):
            return JSONResponse({"detail": "Not Found"}, status_code=404)

        candidate = (root / rel_path).resolve()
        if not candidate.is_relative_to(root):
            return JSONResponse({"detail": "Not Found"}, status_code=404)

        if candidate.is_file():
            target = candidate
        elif (
            rel_path == "assets" or rel_path.startswith("assets/") or PurePosixPath(rel_path).suffix
        ):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        else:
            target = index_file

        cache_control = _cache_header(rel_path, target, index_file)
        return FileResponse(target, headers={"Cache-Control": cache_control})

    # FastAPI'nin `/api/*` ve `/health` rotalarından sonra her yolu yakalar.
    app.mount("/", request_response(serve_panel))
