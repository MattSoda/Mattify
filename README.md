# Mattify

Mattify is a Telegram Mini App and bot for music listening, audio recognition, playlists,
and Song DNA discovery.

## Phase 1 setup

1. Copy `.env.example` to `.env` and configure `BOT_TOKEN` and `BOT_USERNAME`.
2. Start PostgreSQL and Redis:
   ```powershell
   docker compose up -d postgres redis
   ```
3. Install and migrate the backend:
   ```powershell
   cd backend
   python -m pip install -r requirements.txt
   alembic upgrade head
   python -m uvicorn app.main:app --reload --port 8000
   ```
4. Install and run the frontend:
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```

To run Phase 2 locally with Docker, start the full stack:

```powershell
docker compose up -d --build
```

Then start the ARQ worker if running without Docker:

```powershell
cd backend
python -m app.workers.runner
```

The Mini App API is available at `/api/me`. Requests must include:

```text
Authorization: tma <Telegram initData>
```

## Runtime requirements

- Set `WEBAPP_URL` to the public HTTPS origin that serves the frontend.
- Set `AUDD_API_KEY` only when using AudD recognition.
- A private Telegram channel must exist and the bot must be able to post audio files to it.
- Docker Desktop is recommended for PostgreSQL, Redis, the API, and the ARQ worker.

## Deploying with Vercel and Railway

This deployment uses Vercel for the Mini App frontend and Railway for the FastAPI
backend, ARQ worker, PostgreSQL, and Redis. No custom domain is required; Vercel
provides an HTTPS `*.vercel.app` URL.

1. Push the project to a GitHub repository and import it into Vercel. Set the project
   root directory to `frontend`, build command to `npm run build`, and output directory
   to `dist`. Deploy once to obtain the Vercel HTTPS URL.
2. In Railway, create PostgreSQL and Redis services. Create an API service and a
   separate worker service from the same repository. Set each service's root directory
   to `/backend` and use its `Dockerfile`.
3. Configure the API service start command as:
   ```sh
   sh -c 'alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}'
   ```
   Configure the worker service start command as:
   ```sh
   python -m app.workers.runner
   ```
4. Set the API and worker environment variables in Railway: `BOT_TOKEN`,
   `BOT_USERNAME`, `STORAGE_CHANNEL_ID`, `DATABASE_URL`, `REDIS_URL`, and
   `ENVIRONMENT=production`. Use Railway's private service URLs for PostgreSQL and
   Redis; `DATABASE_URL` must use the `postgresql+asyncpg://` scheme.
5. After Railway gives the API a public HTTPS URL, set these API variables:
   - `WEBAPP_URL`: the Vercel deployment URL (the exact `https://...vercel.app` origin)
   - `BOT_WEBHOOK_URL`: the Railway API URL followed by `/telegram/webhook`
6. In Vercel project environment variables, set `VITE_API_BASE_URL` to the Railway
   API HTTPS origin. Redeploy the frontend after changing it.
7. Ensure the bot can post to the private storage channel, then restart/redeploy both
   Railway services so they load the configured variables.

For local development, leave `VITE_API_BASE_URL` unset; Vite proxies `/api` and
`/telegram` requests to `http://localhost:8000`.
