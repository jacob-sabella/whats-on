# What's On

What's on live TV right now, limited to the things you like.

![Liking two shows and a genre, then seeing only those under For you](docs/demo.gif)

It reads a TV guide in the standard XMLTV format, so it works with
[Dispatcharr](https://github.com/Dispatcharr/Dispatcharr) or anything else that produces one.
It only reads from your guide source and never changes it.

- **For you**: what's on now and later that matches your likes. Empty until you like something.
- **Browse**: the whole guide, with ♥ and ✕ on every show. The search is fuzzy: "law and order"
  finds "Law & Order", and typos, initials and missing letters are fine.
- **My likes**: shows, keywords, genres, channel groups and channels to like or hide.
- **`/widget`**: a compact list to embed in a dashboard.
- **`/mcp`**: MCP tools, so you can ask an assistant what's on or tell it what you like.

| For you | Browse |
| --- | --- |
| ![For you: what's on now that matches your likes](docs/for-you.png) | ![Browse: the whole guide with search and filters](docs/browse.png) |
| **My likes** | **On a phone** |
| ![My likes: shows, keywords, genres and channel groups](docs/my-likes.png) | <img src="docs/phone.png" alt="For you on a phone" width="260"> |

The shows and artwork in these pictures are made up.

## Run it

```sh
cp .env.example .env    # set the address of your guide
docker compose up -d --build
```

Then open <http://localhost:8095>. Without Docker, with [uv](https://docs.astral.sh/uv/):

```sh
WHATSON_XMLTV_URL=http://dispatcharr.local:9191/output/epg uv run whats-on
```

| Variable | Default | |
| --- | --- | --- |
| `WHATSON_XMLTV_URL` | required | XMLTV guide, plain or gzipped |
| `WHATSON_M3U_URL` | none | Matching playlist. Adds channel groups and the Watch button |
| `WHATSON_REFRESH_MINUTES` | `60` | How often to fetch the guide |
| `WHATSON_DATA_DIR` | `data` | Your likes (`flags.json`) and the last good guide |
| `WHATSON_MCP_TOKEN` | none | Turns on `/mcp` and is the bearer token it asks for |
| `WHATSON_MCP_ACCESS_TEAM`, `WHATSON_MCP_ACCESS_AUD` | none | Accept Cloudflare Access logins on `/mcp` |
| `TZ` | `UTC` in Compose | Time zone for the times the MCP tools report |
| `WHATSON_HOST`, `WHATSON_PORT` | `127.0.0.1`, `8095` | Listening address outside Docker |
| `WHATSON_BIND`, `WHATSON_PORT` | `127.0.0.1`, `8095` | Published address with Docker Compose |

There is no login: anyone who can open the page can change your likes. Keep it on your own network
or put it behind a proxy that handles sign-in.

## How it picks

- A ♥ or ✕ on a show beats everything else.
- Otherwise anything hidden (genre, group, channel or keyword) keeps a programme out.
- Shows, keywords and channels you like are always listed. A liked channel shows what's on it now.
- Genres and groups are broad, so they get separate lists of up to 8 titles, best matches first.
- Each show appears once, however many episodes or channels it's on.

If the guide source goes down, the last good copy stays in use, including after a restart.

## Dashboards

<img src="docs/widget.png" alt="The widget: five programmes with the time left on each" width="420">

Embed `http://<host>:8095/widget` in an iframe (Homarr, Home Assistant and similar).
`/widget?limit=4` changes the number of rows. A dashboard served over HTTPS can only embed it over
HTTPS. For anything custom, use `/api/picks`; the API is described at `/docs`.

## Talk to it (MCP)

Set `WHATSON_MCP_TOKEN` (`openssl rand -hex 32`) and restart. For Claude Code:

```sh
claude mcp add --transport http whats-on http://localhost:8095/mcp \
  --header "Authorization: Bearer <token>"
```

| Tool | |
| --- | --- |
| `whats_on` | What's on now and later that you like |
| `search_guide` | Fuzzy search of the whole guide |
| `list_likes`, `change_likes` | See, like, hide or clear shows, keywords, genres, groups and channels |
| `list_choices` | Titles, genres, groups and channels there are to like |
| `get_stream` | A channel's stream address, for a player on your network |
| `refresh_guide` | Fetch the guide now |

Cloud assistants need a public HTTPS address and a login. One way is a Cloudflare Tunnel that
exposes only `/mcp`, behind a Cloudflare Access application with managed OAuth. Set
`WHATSON_MCP_ACCESS_TEAM` (`<team>.cloudflareaccess.com`) and `WHATSON_MCP_ACCESS_AUD` (the
application's audience tag) so the app checks each login itself. Don't expose the rest of the app.

## Development

```sh
uv run pytest
uv run ruff check && uv run ruff format --check
```

MIT licensed.
