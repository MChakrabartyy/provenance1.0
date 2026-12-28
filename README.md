# Unsum

Unsum reads the CSV files your brokers export and shows what you are really exposed to across all your
accounts, with options counted as the shares they behave like. Every number opens into the arithmetic behind
it, down to the line in the file it came from.

It is a calculator. It does not connect to a broker, place trades or give advice. The sample account is
invented: `backend/scripts/make_sample.py` writes a year of files in the layouts brokers export.

## What is here

| Folder | What it holds |
| --- | --- |
| `backend/unsum/engine` | The calculations. Plain data in, plain data out, with no database or web code |
| `backend/unsum/importing` | Reading broker files, and holding back rows that do not make sense |
| `backend/unsum/api` | The HTTP API, at `/api` |
| `backend/unsum/assistant.py` | The MCP server, at `/mcp`, for AI assistants |
| `backend/unsum/sources` | Optional live data: Treasury rates, SEC industry codes and Tiingo prices |
| `frontend` | The website, in React |
| `docs/design.md` | What Unsum is for and why it is built this way |
| `docs/case-study.md` | What was built, what it does and what was measured |

## Run it

You need Python 3.12 or newer, [uv](https://docs.astral.sh/uv/) and Node 22 or newer.

```sh
cd backend
uv sync
DATABASE_URL=sqlite:///unsum.db UNSUM_SECRET=dev UNSUM_INSECURE_COOKIES=1 uv run uvicorn unsum.main:app --port 8000
```

```sh
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Without `DATABASE_URL` the sample portfolio still works, and accounts are off.

## Run it as one container

```sh
docker build -t unsum .
docker run -p 8000:8000 -e DATABASE_URL=... -e UNSUM_SECRET=... unsum
```

It serves the website, the API and the MCP server from one address and listens on `$PORT`. It works on any host that
runs containers. Everything that must last is in the database.

## Use it from an AI assistant

Add `https://your-address/mcp` as a remote MCP server. Without a token it answers about the sample account. For your own
portfolio, create a token in Settings and send it as `Authorization: Bearer <token>`. The tools can only read.

## Test it

```sh
cd backend
uv run pytest
uv run ruff check .
```

Set `TEST_POSTGRES_URL` to run the API tests on Postgres as well. The tests erase that database.

```sh
cd frontend
npm test
npm run build
```

## Settings

All of them are environment variables. `.env.example` lists them.
