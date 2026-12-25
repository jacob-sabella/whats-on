# What's On

What's on live TV right now, limited to the things you like.

It reads a TV guide in the standard XMLTV format, so it works with
[Dispatcharr](https://github.com/Dispatcharr/Dispatcharr) or anything else that produces one.
It only reads from your guide source and never changes it.

- **For you**: what's on now and later that matches your likes. Empty until you like something.
- **Browse**: the whole guide, searchable, with ♥ and ✕ on every show.
- **My likes**: shows, keywords, genres, channel groups and channels to like or hide.
- **`/widget`**: a compact list to embed in a dashboard.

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

Embed `http://<host>:8095/widget` in an iframe (Homarr, Home Assistant and similar).
`/widget?limit=4` changes the number of rows. A dashboard served over HTTPS can only embed it over
HTTPS. For anything custom, use `/api/picks`; the API is described at `/docs`.

## Development

```sh
uv run pytest
uv run ruff check && uv run ruff format --check
```

MIT licensed.
