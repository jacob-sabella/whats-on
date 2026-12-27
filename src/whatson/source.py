"""Keeps a current guide in memory and the last good copy on disk."""

import asyncio
import logging
import time
from pathlib import Path

import httpx

from .config import Config
from .guide import Guide, parse_guide, parse_m3u

log = logging.getLogger(__name__)
RETRY_MINUTES = 5


class Source:
    def __init__(self, config: Config, transport: httpx.AsyncBaseTransport | None = None):
        self.config = config
        self.guide = Guide({}, ())
        self.fetched_at: int | None = None
        self.error: str | None = None
        self._transport = transport
        self._xmltv = config.data_dir / "guide.xmltv"
        self._m3u = config.data_dir / "playlist.m3u"

    def load_saved(self) -> None:
        if not self._xmltv.exists():
            return
        try:
            self.guide = self._parse(self._xmltv.read_bytes(), self._saved_playlist())
            self.fetched_at = int(self._xmltv.stat().st_mtime)
        except Exception:
            log.exception("could not read the saved guide")

    async def refresh(self) -> bool:
        """Fetch the guide. On any failure the previous one stays in use."""
        try:
            async with httpx.AsyncClient(
                timeout=60, follow_redirects=True, transport=self._transport
            ) as client:
                xmltv = (await client.get(self.config.xmltv_url)).raise_for_status().content
                m3u = await self._fetch_playlist(client)
            guide = await asyncio.to_thread(self._parse, xmltv, m3u)
            if guide.ends <= time.time():
                raise ValueError("the guide has nothing on now or later")
            self._save(self._xmltv, xmltv)
            self._save(self._m3u, m3u.encode())
        except Exception as error:
            log.warning("guide refresh failed: %s: %s", type(error).__name__, error)
            self.error = "Couldn't refresh the guide."
            return False
        self.guide, self.fetched_at, self.error = guide, int(time.time()), None
        log.info("guide: %d channels, %d programmes", len(guide.channels), len(guide.programmes))
        return True

    async def run(self) -> None:
        while True:
            fresh = await self.refresh()
            minutes = self.config.refresh_minutes
            await asyncio.sleep(60 * (minutes if fresh else min(RETRY_MINUTES, minutes)))

    async def _fetch_playlist(self, client: httpx.AsyncClient) -> str:
        if not self.config.m3u_url:
            return ""
        try:
            return (await client.get(self.config.m3u_url)).raise_for_status().text
        except httpx.HTTPError as error:
            log.warning("playlist refresh failed: %s: %s", type(error).__name__, error)
            return self._saved_playlist()

    def _saved_playlist(self) -> str:
        return self._m3u.read_text("utf-8") if self._m3u.exists() else ""

    @staticmethod
    def _parse(xmltv: bytes, m3u: str) -> Guide:
        guide = parse_guide(xmltv, parse_m3u(m3u))
        _ = guide.index  # built here, so the first search doesn't wait for it
        return guide

    @staticmethod
    def _save(path: Path, content: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_bytes(content)
        temporary.replace(path)
