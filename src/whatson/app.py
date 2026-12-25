import asyncio
import time
from contextlib import AsyncExitStack, asynccontextmanager, suppress
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

import httpx
from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, StringConstraints
from starlette.routing import Route

from .config import Config
from .flags import Flags, Kind, Verdict
from .gate import Gate
from .picks import Pick, browse, choose, facets
from .source import Source
from .tools import build

STATIC = Path(__file__).parent / "static"
FlagValue = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class FlagChange(BaseModel):
    kind: Kind
    value: FlagValue
    verdict: Verdict | None


def create_app(config: Config, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    source = Source(config, transport)
    flags = Flags.load(config.data_dir / "flags.json")

    mcp = build(source, flags) if config.mcp_enabled else None

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        async with AsyncExitStack() as stack:
            if mcp:
                await stack.enter_async_context(mcp.session_manager.run())
            source.load_saved()
            task = asyncio.create_task(source.run())
            yield
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    app = FastAPI(title="What's On", lifespan=lifespan)

    def status() -> dict[str, object]:
        ends = source.guide.ends
        return {
            "ready": ends > time.time(),
            "fetched_at": source.fetched_at,
            "guide_ends": ends or None,
            "error": source.error,
        }

    def present(pick: Pick) -> dict[str, object]:
        p, channel = pick.programme, pick.programme.channel
        return {
            "title": p.title,
            "subtitle": p.subtitle,
            "description": p.description,
            "episode": p.episode,
            "year": p.year,
            "categories": p.categories,
            "image": p.image,
            "start": p.start,
            "stop": p.stop,
            "channel": {
                "name": channel.name,
                "number": channel.number,
                "group": channel.group,
                "logo": channel.logo,
                "watch": f"watch.m3u?channel={quote(channel.id, safe='')}"
                if channel.stream
                else None,
            },
            "why": [{"kind": k, "value": v} for k, v in pick.match.reasons] if pick.match else [],
            "also_on": pick.also_on,
            "next_start": pick.next_start,
            "flag": flags.get("title", p.title),
        }

    @app.get("/api/picks")
    def get_picks(
        hours: Annotated[float, Query(gt=0, le=72)] = 12,
        genre_limit: Annotated[int, Query(ge=0, le=50)] = 8,
    ):
        picks = choose(source.guide, flags, int(time.time()), hours, genre_limit)
        return {
            "status": status(),
            "has_likes": flags.any_likes,
            "now": [present(p) for p in picks.now],
            "now_genres": [present(p) for p in picks.now_genres],
            "later": [present(p) for p in picks.later],
            "later_genres": [present(p) for p in picks.later_genres],
        }

    @app.get("/api/browse")
    def get_browse(
        q: str = "",
        category: str = "",
        group: str = "",
        now: bool = False,
        limit: Annotated[int, Query(ge=1, le=200)] = 60,
    ):
        found = browse(
            source.guide, int(time.time()), query=q, category=category, group=group, only_now=now
        )
        return {
            "status": status(),
            "total": len(found),
            "items": [present(p) for p in found[:limit]],
        }

    @app.get("/api/facets")
    def get_facets():
        return facets(source.guide)

    @app.get("/api/flags")
    def get_flags():
        return flags.entries()

    @app.put("/api/flags")
    async def put_flag(change: FlagChange):
        flags.set(change.kind, change.value, change.verdict)
        return flags.entries()

    @app.get("/watch.m3u")
    def watch(channel: str):
        found = source.guide.channels.get(channel)
        if not found or not found.stream:
            raise HTTPException(404, "No stream for that channel")
        return Response(
            f"#EXTM3U\n#EXTINF:-1,{found.name}\n{found.stream}\n",
            media_type="audio/x-mpegurl",
            headers={"Content-Disposition": 'attachment; filename="watch.m3u"'},
        )

    @app.get("/healthz")
    def health():
        return {"ok": True}

    @app.get("/widget", include_in_schema=False)
    def widget():
        return FileResponse(STATIC / "widget.html")

    if mcp:
        # Every request needs a credential, which a DNS rebinding page can't supply.
        security = TransportSecuritySettings(enable_dns_rebinding_protection=False)
        mcp_app = mcp.streamable_http_app(
            stateless_http=True, json_response=True, transport_security=security
        )
        app.router.routes.append(Route("/mcp", Gate(mcp_app, config)))

    app.mount("/", StaticFiles(directory=STATIC, html=True))
    return app
