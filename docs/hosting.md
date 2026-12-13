# Put Postwell online for free

This setup costs nothing to start. Free plans change, so check each company's pricing page
before you sign up. You open every account yourself.

| Part | Service | Why |
| --- | --- | --- |
| Web app | [Vercel](https://vercel.com) Hobby plan | Builds and runs Postwell straight from GitHub on every push |
| Database and files | [Supabase](https://supabase.com) free project | Postgres for your data plus storage for photos and videos, in one account |
| Timer | GitHub Actions in your own repo | Publishes scheduled posts and pulls new messages every 10 minutes |

Render is also supported (see the end of this page). If you have a small VPS (from about $4 a
month), `docker compose up -d` runs everything on it, database included.

## 1. Supabase project

1. Sign up at supabase.com (signing in with GitHub is quickest) and create a project named
   `postwell`. Pick the region closest to your customers. For Nigeria, a Europe region is a good
   choice. Save the database password somewhere safe.
2. Click **Connect** at the top of the project, choose **Transaction pooler** (port 6543), and
   copy the connection string. Put your database password in place of `[YOUR-PASSWORD]`. This
   is your `DATABASE_URL`. Vercel starts and stops the app often, and the transaction pooler is
   made for that. (On Render or a VPS, the **Session pooler** is the better pick.)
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

## 2. Web app (Vercel)

1. Sign in at vercel.com with GitHub, choose **Add New > Project** and import your Postwell repo.
   Leave the root directory as it is. Vercel reads `vercel.json`, builds the web app and runs the
   Python server from `index.py`.
2. Before you deploy, open **Environment Variables** and add:
   - `SECRET_KEY`: a long random value. Make one with `openssl rand -hex 32`. Never change it after
     you connect channels, because saved tokens are locked with it.
   - `DATABASE_URL`: the transaction pooler string from Supabase
   - `ADMIN_EMAILS`: your own email. That account becomes the platform admin when you sign up.
   - `CRON_SECRET`: another long random value. It protects the timer address.
   - `STORAGE_BACKEND`: `s3`
   - `S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_REGION`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`,
     `S3_PUBLIC_BASE_URL`: from Supabase
   - `PUBLIC_BASE_URL` can stay empty. Postwell uses your Vercel address. Fill it in when you
     add your own domain.
3. Click **Deploy**. When it is live, open the address and sign up with the email you put in
   `ADMIN_EMAILS`. You will see **Admin console** in the side menu.
4. When your team has joined, turn off open sign up in **Admin > Settings**. You can still invite
   people from **Settings > Team**.

Photos and videos go from the browser straight to Supabase, so big videos work even though
Vercel limits the size of a single request.

## 3. Timer for scheduled posts

Vercel runs the app only when someone visits, and the Hobby plan's own timer (in `vercel.json`)
runs once a day. The workflow in `.github/workflows/jobs.yml` calls the site every 10 minutes so
posts go out on time. To turn it on, open your repo on GitHub, go to **Settings > Secrets and
variables > Actions** and add two repository secrets:

- `POSTWELL_URL`: your site address, like `https://postwell-yourname.vercel.app`
- `CRON_SECRET`: the same value you gave Vercel

Then open the **Actions** tab, pick **Run scheduled jobs** and click **Run workflow** once to test
it. **Admin > System** shows when the jobs last ran and what started them.

GitHub may run scheduled workflows a few minutes late when it is busy, and it pauses them in a
repo with no activity for 60 days. Pushing any change starts them again. Webhooks from Meta and
Paystack still arrive straight away.

Supabase pauses a free project after about a week with no activity. The timer talks to the
database every 10 minutes, so this should not happen while the timer runs. You can resume a
paused project from the Supabase dashboard.

## 4. Turn on AI (optional)

In Postwell, open **Settings > AI**, click a preset such as Groq, paste a key from that service and
click **Test it**. You can also set `AI_BASE_URL`, `AI_API_KEY` and `AI_MODEL` on the server so
every workspace gets AI by default.

## 5. Connect your channels

See [connect-platforms.md](connect-platforms.md).

## Updating

Vercel (or Render) redeploys when you push to `main`. Postwell adds new tables on start by itself. If a future
version changes existing tables, its release notes will say what to run.

## Backups

Supabase's free plan has no automatic backups you can download. For your own copy, run this from
time to time:

```bash
pg_dump "$DATABASE_URL" > postwell-backup.sql
```

## Other host: Render

1. Sign up at render.com with GitHub and let it see your Postwell repo.
2. Choose **New > Blueprint** and pick the repo. Render reads `render.yaml`.
3. Fill in the values it asks for (use the Supabase **Session pooler** string here):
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

### Render's free servers fall asleep

Render's free plan stops the server after about 15 minutes with no visits. While it sleeps,
scheduled posts wait and new messages are not pulled. Two fixes:

- Use a free uptime checker (for example cron-job.org or UptimeRobot) to open
  `https://your-address/api/health` every 10 minutes. Check that this is allowed on your plan.
- Or move to a paid plan or a small VPS when you start relying on scheduling.

Webhooks from Meta and Paystack wake the server up, so messages still arrive, just a little later.

Supabase pauses a free project after about a week with no activity. A running Postwell server
talks to the database all the time, so this only happens if the server is off for a long time.
You can resume a paused project from the Supabase dashboard.
