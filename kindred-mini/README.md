# Kindred mini (beta)

A tiny skill-swap social app: weekly letters, two-way skill matches, and local meetups.
Backend is one Python file with a SQLite database. No libraries to install.

## Run it on your computer

1. Install Python 3.9 or newer.
2. In this folder run: `python3 server.py`
3. Open http://localhost:8000

To try it from your Android phone on the same Wi-Fi, open `http://<your-computer's-IP>:8000`.

## Put it online (free options)

- **Render.com**: New → Web Service → connect a GitHub repo with these files.
  Start command: `python3 server.py`. Render sets `PORT` for you.
  Add a persistent disk and set `DB_PATH=/data/kindred.db`, or the data resets on each deploy.
- **Railway / Fly.io / any VPS**: same start command; keep `kindred.db` on a persistent volume.

Once it's on an `https://` address, Android users can open it in Chrome and tap
⋮ → **Install app** / **Add to Home screen**, and it opens like a normal app.

## Make an APK to share (no coding, about 10 minutes)

You need Kindred online at an `https://` address first (see Render above).

1. Open https://www.pwabuilder.com and paste your Kindred address, e.g. `https://kindred-xyz.onrender.com`.
2. Click **Package for stores**, then **Google Play** → **Generate package**.
   Package ID: something like `com.yourname.kindred`. Signing key: **New**.
3. Download the zip. Inside you'll find:
   - `*.apk`: send this to friends (WhatsApp, Google Drive, email).
   - `signing.keystore` + `signing-key-info.txt`: **keep these safe**. You need them for every update.
   - `assetlinks.json`: put it on your server at `/.well-known/assetlinks.json`
     (replace the placeholder `static/.well-known/assetlinks.json`; server.py serves it). Without it, the app shows a small browser bar at the top.
4. Friends install it: open the APK on the phone → allow **Install unknown apps** for WhatsApp/Files when asked → **Install**.

The APK is a wrapper around your website, so when you update the site, everyone's app updates too. No new APK needed.

## Files

- `server.py`: API + serves the app. Data in `kindred.db`.
- `static/index.html`: the whole frontend.
- `static/manifest.json`, `static/icon-*.png`, `static/sw.js`: make it installable and APK-ready.

## API

All endpoints except `/api/join` need `Authorization: Bearer <token>`.

| Method | Path | What it does |
|---|---|---|
| POST | /api/join | Create account → `{token, me}` |
| GET / PUT | /api/me | Read or update your profile |
| GET / POST | /api/letters | This week's letters / write yours (one per week) |
| POST | /api/letters/{userId}/thanks | Toggle "I learned something" |
| GET | /api/matches | People whose skills fit yours |
| GET / POST | /api/events | Upcoming meetups / host one |
| POST | /api/events/{id}/rsvp | Toggle going |
| DELETE | /api/events/{id} | Cancel (host only) |

## Beta limits

- Sign-in is a token stored on the device: no password or phone OTP yet,
  so logging out or clearing the browser loses access to that account.
- No moderation, reporting or blocking yet. Add these before inviting strangers.
- Single server with SQLite: fine for a few hundred users.
