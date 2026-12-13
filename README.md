# Postwell

Postwell is a free, open source social media manager for small businesses and creators.
Write a post once and send it to every platform, answer every comment and message from one
inbox, let rules or AI reply for you, and see which posts actually bring in sales.

You host it yourself, so your data stays yours and there is no monthly fee.

## What it does

- **Post everywhere.** Facebook Pages, Instagram, Threads, X, LinkedIn, TikTok, YouTube,
  Telegram, Bluesky and Mastodon. Change the text per platform, add photos and videos, add a
  first comment, schedule it, or import a month of posts from a CSV file.
- **One inbox.** Comments, messages and mentions from every channel, including WhatsApp
  Business. Reply, reply privately, pick a saved reply, and mark done or spam.
- **Auto replies.** Rules that answer by keyword (English, Pidgin and Hausa work), first
  message, business hours or closed hours. Each rule can reply with fixed text, a saved reply,
  or an AI reply. Complaints and refund requests always wait for a person.
- **Optional AI.** Works with any service that speaks the OpenAI chat format, including free
  tiers from Groq, OpenRouter and Google Gemini, or Ollama on your own computer. AI writes reply
  drafts, hooks, captions, hashtags and video scripts. It only uses the business facts you give it.
- **Workspaces and teams.** One server can run many businesses (tenants). Each has its own
  channels, inbox, rules and sales. Invite your team as owner, admin, editor or viewer, and
  require approval before editors' posts go out.
- **Stats.** Reach, engagement, follower growth, reply time, best times to post (from your own
  data), top posts, and a table per channel.
- **Sales tracking.** Products with stock, orders (record them straight from a conversation),
  contacts that move from lead to customer, and short links that count clicks and tie orders
  back to the post and platform that brought them. Paystack payments can come in on their own.
- **Content studio.** A hook checker that scores your first line, a library of hook styles and
  post ideas, and plain tips for video and text on each platform. See [docs/hooks.md](docs/hooks.md).
- **Video attention check (optional, experimental).** Sends a video through Meta's TRIBE v2
  research model to show where attention is likely to rise and drop. Needs a GPU and is for
  non-commercial use only. See [neuro-scorer/](neuro-scorer/README.md).
- **Admin console.** For whoever runs the server: users, workspaces, plans, suspensions,
  every channel and post, failed jobs, sales across all workspaces, CSV exports, sign-up and
  limit settings, an announcement banner, maintenance mode and a full audit log.
  See [docs/admin.md](docs/admin.md).
- **Access keys and AI assistants.** Make a key with read, change or admin rights, then connect
  any MCP client to the built-in MCP server so it can help run things.
  See [docs/agent-access.md](docs/agent-access.md).
- **Demo channel.** Try everything with no keys. It fakes posts, stats, comments and messages.

## Try it on your computer

You need Python 3.11 or newer and Node 20 or newer.

```bash
git clone https://github.com/Baffaabba/postwell.git
cd postwell

# Server
cd backend
python -m venv .venv
source .venv/bin/activate          # on Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp ../.env.example .env
uvicorn app.main:app --reload      # http://localhost:8000/docs shows the API

# Web app, in a second terminal
cd frontend
npm install
npm run dev                        # open http://localhost:5173
```

Create your account (the first account becomes the server admin), go to **Channels**, add
**Demo**, and wait a minute. Comments and messages start coming in so you can try rules and replies.

Or with Docker:

```bash
cp .env.example .env
docker compose up -d               # open http://localhost:8000
```

## Put it online for free

[docs/hosting.md](docs/hosting.md) walks through a setup that costs nothing to start:
Vercel (web app), Supabase (Postgres database plus storage for photos and videos) and a
GitHub Actions timer for scheduled posts. Render and Docker on a VPS work too.

## Connect real accounts

Each platform needs its own developer app and keys, which you create on that platform. Postwell
then only needs you to paste them. [docs/connect-platforms.md](docs/connect-platforms.md) has
the steps for each one. Telegram, Bluesky and Mastodon take about two minutes. Meta, TikTok and
X need an app review before you can post for other people's accounts.

## How it is built

- **Server:** Python, FastAPI, SQLAlchemy. Postgres in production, SQLite for testing. A
  background loop publishes scheduled posts and pulls new stats and messages. Tokens are stored
  encrypted.
- **Web app:** React, TypeScript, Vite, Tailwind CSS, TanStack Query, Recharts.
- **Tests:** `cd backend && python -m pytest -q`

More detail in [docs/architecture.md](docs/architecture.md).

## Contributing

Issues and pull requests are welcome. Good first areas: more platforms (Pinterest, Google
Business Profile), more languages for auto reply words, and more hook styles.

## License

MIT. See [LICENSE](LICENSE). The optional neuro-scorer uses TRIBE v2, which has its own
non-commercial license (CC BY-NC 4.0).
