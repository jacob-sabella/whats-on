import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Config:
    xmltv_url: str
    m3u_url: str | None = None
    data_dir: Path = Path("data")
    refresh_minutes: float = 60
    host: str = "127.0.0.1"
    port: int = 8095
    mcp_token: str | None = field(default=None, repr=False)
    mcp_access_team: str | None = None
    mcp_access_aud: str | None = None

    @property
    def mcp_enabled(self) -> bool:
        return bool(self.mcp_token or self.mcp_access_aud)

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "Config":
        url = env.get("WHATSON_XMLTV_URL", "").strip()
        if not url:
            raise ValueError("set WHATSON_XMLTV_URL to the address of an XMLTV guide")
        minutes = float(env.get("WHATSON_REFRESH_MINUTES") or 60)
        if not minutes >= 1:
            raise ValueError("WHATSON_REFRESH_MINUTES must be at least 1")
        token = env.get("WHATSON_MCP_TOKEN", "").strip() or None
        if token and len(token) < 24:
            raise ValueError("WHATSON_MCP_TOKEN must be at least 24 characters")
        team = env.get("WHATSON_MCP_ACCESS_TEAM", "").strip() or None
        aud = env.get("WHATSON_MCP_ACCESS_AUD", "").strip() or None
        if bool(team) != bool(aud):
            raise ValueError("set WHATSON_MCP_ACCESS_TEAM and WHATSON_MCP_ACCESS_AUD together")
        return cls(
            xmltv_url=url,
            m3u_url=env.get("WHATSON_M3U_URL", "").strip() or None,
            data_dir=Path(env.get("WHATSON_DATA_DIR") or "data"),
            refresh_minutes=minutes,
            host=env.get("WHATSON_HOST") or "127.0.0.1",
            port=int(env.get("WHATSON_PORT") or 8095),
            mcp_token=token,
            mcp_access_team=team,
            mcp_access_aud=aud,
        )
