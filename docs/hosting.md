# Put Postwell online for free

This setup costs nothing to start. Free plans change, so check each company's pricing page
before you sign up. You open every account yourself.

| Part | Service | Why |
| --- | --- | --- |
| Web server | [Render](https://render.com) free web service | Runs the Docker image straight from GitHub |
| Database | [Neon](https://neon.tech) free Postgres | Your data survives restarts |
| Photos and videos | [Cloudflare R2](https://developers.cloudflare.com/r2/) | Free storage tier and no download fees |

Other good options: Koyeb or Fly.io for the server, Supabase for Postgres, Backblaze B2 for files.
If you have a small VPS (from about $4 a month), `docker compose up -d` runs everything on it,
database included, and never sleeps.

## 1. Database (Neon)

1. Create a project. Pick the region closest to your customers.
2. Copy the connection string. It looks like
   `postgresql://user:password@ep-xxx.eu-central-1.aws.neon.tech/neondb?sslmode=require`.

## 2. File storage (Cloudflare R2)

1. In Cloudflare, open R2 and create a bucket, for example `postwell-media`.
2. In the bucket settings, turn on public access (the r2.dev address is fine to start). Copy the
   public address, for example `https://pub-xxxx.r2.dev`.
3. Create an R2 API token with read and write access to that bucket. Copy the access key, the
   secret key and the S3 endpoint (`https://<account-id>.r2.cloudflarestorage.com`).

Instagram, Threads and TikTok fetch your photos and videos from a public link, which is why the
files must be public.

## 3. Web server (Render)

1. Push this repo to your GitHub (fork it or use your own copy).
2. In Render, choose **New > Blueprint** and pick the repo. Render reads `render.yaml`.
3. Fill in the values it asks for:
   - `DATABASE_URL`: the Neon connection string
   - `PUBLIC_BASE_URL`: your Render address, for example `https://postwell-abcd.onrender.com`
     (you can fill it in after the first deploy and redeploy)
   - `S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_PUBLIC_BASE_URL`: from R2
4. Deploy. When it is live, open the address and create your account. The first account is the
   server admin.
5. In **Settings > Environment** on Render, set `ALLOW_SIGNUP=false` once your team has joined.
   You can still invite people from **Settings > Team** in Postwell.

`SECRET_KEY` is made for you. Never change it after you connect channels, because saved tokens
are locked with it.

### Free servers fall asleep

Render's free plan stops the server after about 15 minutes with no visits. While it sleeps,
scheduled posts wait and new messages are not pulled. Two fixes:

- Use a free uptime checker (for example cron-job.org or UptimeRobot) to open
  `https://your-address/api/health` every 10 minutes. Check that this is allowed on your plan.
- Or move to a paid plan or a small VPS when you start relying on scheduling.

Webhooks from Meta and Paystack wake the server up, so messages still arrive, just a little later.

## 4. Turn on AI (optional)

In Postwell, open **Settings > AI**, click a preset such as Groq, paste a key from that service and
click **Test it**. You can also set `AI_BASE_URL`, `AI_API_KEY` and `AI_MODEL` on the server so
every workspace gets AI by default.

## 5. Connect your channels

See [connect-platforms.md](connect-platforms.md).

## Updating

Render redeploys when you push to `main`. Postwell adds new tables on start by itself. If a future
version changes existing tables, its release notes will say what to run.

## Backups

Neon keeps a short history on the free plan. For your own copy, run this from time to time:

```bash
pg_dump "$DATABASE_URL" > postwell-backup.sql
```
