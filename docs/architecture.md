# How Postwell is built

## Layout

```
backend/            FastAPI server
  app/
    main.py         app setup, health, public config, short links, serves the web app
    config.py       all settings (read from environment or .env)
    models.py       database tables
    routers/        API endpoints, one file per area
    providers/      one file per platform, all with the same interface
    services/       publishing, inbox, auto replies, AI, stats, orders, links, storage
    playbook/       hook library, hook checker and best practice guide
    scheduler.py    background loop
  tests/
frontend/           React web app (Vite, TypeScript, Tailwind)
neuro-scorer/       optional GPU service for the video attention check
docs/
```

## Workspaces

Every row that belongs to a business has a `workspace_id`. Each request sends an
`X-Workspace-Id` header and the server checks the user's role in that workspace before doing
anything. Roles: owner, admin, editor, viewer. Admins manage channels, rules and the team.
Editors post and reply. Viewers read.

## Platforms

Each platform is a `Provider` class in `backend/app/providers/`. They all offer the same
methods: connect (token form) or authorize and exchange code (sign in), refresh, publish,
comment, post and account stats, fetch inbox, reply and private reply. Adding a platform means
writing one new file and listing it in `providers/__init__.py`.

Sign in uses OAuth 2 with PKCE where the platform supports it. Access tokens and other secrets
are encrypted with a key made from `SECRET_KEY` before they are saved.

The `demo` provider fakes everything so you can try the app with no keys. Put `#fail` in a
post to see how failures look.

## Posting

A post has one target per channel. Each target can have its own text. When a post is due, the
publisher sends each target, tries again up to 3 times on errors, adds the first comment, and
sets the post to published, partial or failed. Links in the text are swapped for tracked short
links when tracking is on, with the platform name added as the UTM source.

## Inbox and auto replies

New comments, messages and mentions come from webhooks (Meta) or from the regular check
(every 15 minutes, every minute for demo channels). Each new item gets a contact, a guessed
intent (price, order, delivery, availability, complaint, refund, praise, greeting) and a mood.

Rules are checked in order. The first rule that matches answers, unless the same person was
answered recently (cooldown). A rule can send fixed text, a saved reply or an AI reply. AI
replies can be sent right away when the model says it is sure, or saved for approval.
Complaints, refunds and anything listed in the AI settings always wait for a person.

## AI

Postwell talks to any OpenAI style `/chat/completions` endpoint, so it works with Groq,
OpenRouter, Gemini's compatible endpoint, Ollama, LM Studio and others. The model gets the
business facts from Settings, the product list and the recent conversation, and must answer in
JSON with the reply, the intent, the mood and whether it is sure. When AI is off or fails, the
app falls back to saved replies and the built-in hook library.

## Sales

Orders can be linked to a contact, a channel, a post, a short link and the inbox message they
came from. When an order is marked paid, stock goes down and the contact becomes a customer.
The stats page adds up revenue per channel and per post from those links.

## Background work

`scheduler.py` runs a loop every 30 seconds: publish due posts, then check channels that are
due for stats and inbox. It runs inside the web process by default (`RUN_SCHEDULER=true`),
which suits a single free server. On Postgres, an advisory lock makes sure only one copy runs
if you start more servers. You can also run it on its own with `python -m app.scheduler` and set
`RUN_SCHEDULER=false` on the web servers.

## Files

Uploads go to the local disk (`MEDIA_DIR`) or any S3 compatible bucket. Platforms like
Instagram, Threads and TikTok download media from a public link, so the files need a public
address in production.
