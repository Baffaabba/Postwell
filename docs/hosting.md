# Put Postwell online for free

This setup costs nothing to start. Free plans change, so check each company's pricing page
before you sign up. You open every account yourself.

| Part | Service | Why |
| --- | --- | --- |
| Web server | [Render](https://render.com) free web service | Runs the Docker image straight from GitHub |
| Database and files | [Supabase](https://supabase.com) free project | Postgres for your data plus storage for photos and videos, in one account |

That is two accounts in total. Other good options: Neon for Postgres, Cloudflare R2 or Backblaze
B2 for files, Koyeb or Fly.io for the server. If you have a small VPS (from about $4 a month),
`docker compose up -d` runs everything on it, database included, and never sleeps.

## 1. Supabase project

1. Sign up at supabase.com (signing in with GitHub is quickest) and create a project named
   `postwell`. Pick the region closest to your customers. For Nigeria, a Europe region is a good
   choice. Save the database password somewhere safe.
2. Click **Connect** at the top of the project, choose **Session pooler**, and copy the
   connection string. Put your database password in place of `[YOUR-PASSWORD]`. This is your
   `DATABASE_URL`.
3. Open **Storage**, create a bucket named `postwell-media` and make it **Public**.
   Instagram, Threads and TikTok fetch your photos and videos from a public link, which is why
   the bucket must be public.
4. Open **Storage > Settings** (S3 connection). Copy the **Endpoint** and the **Region**, then
   create an access key and copy the access key ID and the secret.

Your file values are:

- `S3_BUCKET`: `postwell-media`
- `S3_ENDPOINT_URL`: the endpoint, like `https://<project-ref>.supabase.co/storage/v1/s3`
- `S3_REGION`: the region shown there, like `eu-central-1`
- `S3_ACCESS_KEY` and `S3_SECRET_KEY`: the key you created
- `S3_PUBLIC_BASE_URL`: `https://<project-ref>.supabase.co/storage/v1/object/public/postwell-media`

## 2. Web server (Render)

1. Sign up at render.com with GitHub and let it see your Postwell repo.
2. Choose **New > Blueprint** and pick the repo. Render reads `render.yaml`.
3. Fill in the values it asks for:
   - `DATABASE_URL`: from Supabase
   - `ADMIN_EMAILS`: your own email. That account becomes the platform admin when you sign up.
   - `S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_REGION`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`,
     `S3_PUBLIC_BASE_URL`: from Supabase
   - `PUBLIC_BASE_URL` can stay empty. Render tells Postwell its own address. Fill it in only if
     you add your own domain later.
4. Deploy. When it is live, open the address and sign up with the email you put in
   `ADMIN_EMAILS`. You will see **Admin** in the side menu.
5. When your team has joined, turn off open sign up in **Admin > Settings**. You can still invite
   people from **Settings > Team**.

`SECRET_KEY` is made for you. Never change it after you connect channels, because saved tokens
are locked with it.

### Free servers fall asleep

Render's free plan stops the server after about 15 minutes with no visits. While it sleeps,
scheduled posts wait and new messages are not pulled. Two fixes:

- Use a free uptime checker (for example cron-job.org or UptimeRobot) to open
  `https://your-address/api/health` every 10 minutes. Check that this is allowed on your plan.
- Or move to a paid plan or a small VPS when you start relying on scheduling.

Webhooks from Meta and Paystack wake the server up, so messages still arrive, just a little later.

Supabase pauses a free project after about a week with no activity. A running Postwell server
talks to the database all the time, so this only happens if the server is off for a long time.
You can resume a paused project from the Supabase dashboard.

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

Supabase's free plan has no automatic backups you can download. For your own copy, run this from
time to time:

```bash
pg_dump "$DATABASE_URL" > postwell-backup.sql
```
