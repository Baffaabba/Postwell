# Connect your platforms

Every platform guards posting behind its own developer app. You create the app on the platform,
copy its keys into the Postwell server settings (`.env` or your host's settings page), restart,
then click **Sign in** on the Channels page.

Postwell shows every address you need to paste (redirect URLs and webhook URLs) at the bottom of
the **Channels** page. They all start with your `PUBLIC_BASE_URL`, so set that first. Most
platforms require `https`, so do this on your live server, not on localhost.

Platforms change their rules often. If a step below doesn't match what you see, follow the
platform's own docs (linked in each section) and the idea stays the same.

## Quick ones (no app review)

### Telegram

1. Message [@BotFather](https://t.me/BotFather), send `/newbot`, and copy the bot token.
2. Add the bot to your channel or group as an admin.
3. In Postwell: Channels > Telegram. Paste the token and your channel username (`@myshop`) or chat ID.

Postwell posts to the channel and reads messages people send to the bot.

### Bluesky

1. In Bluesky, open Settings > Privacy and security > App passwords and make one.
2. In Postwell: Channels > Bluesky. Enter your handle and the app password. Never use your main password.

### Mastodon

1. On your server, open Preferences > Development > New application.
2. Give it the scopes `read` and `write`. Save it and copy the access token.
3. In Postwell: Channels > Mastodon. Enter your server address and the token.

## Meta: Facebook Pages, Instagram and WhatsApp

One Meta app covers all three. Instagram must be a business or creator account linked to a
Facebook Page.

1. Go to [developers.facebook.com](https://developers.facebook.com/apps), create an app of type
   **Business**.
2. Add the products **Facebook Login for Business**, **Instagram** (Instagram API with Facebook
   Login) and, if you want, **WhatsApp** and **Webhooks**.
3. In Facebook Login settings, add the Postwell redirect URLs for Facebook and Instagram as valid
   OAuth redirect URIs.
4. Copy the App ID and App Secret into `META_APP_ID` and `META_APP_SECRET`. Restart Postwell.
5. In Postwell: Channels > Facebook > Sign in. Pick your Pages. Do the same for Instagram.

While the app is in development mode, it works for people who have a role on the app (you and
your team). To manage other businesses' accounts, Meta has to review the app. The permissions
Postwell asks for are:

- Facebook: `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`,
  `pages_manage_engagement`, `pages_read_user_content`, `pages_messaging`, `read_insights`,
  `business_management`
- Instagram: `instagram_basic`, `instagram_content_publish`, `instagram_manage_comments`,
  `instagram_manage_insights`, `instagram_manage_messages`

**No app yet?** For your own Page you can paste a Page token instead: open the
[Graph API Explorer](https://developers.facebook.com/tools/explorer/), pick your app and Page,
add the permissions above, generate a Page access token, then use **Paste a token** in Postwell.
These tokens expire, so Sign in is better for daily use.

### Webhooks (comments and messages in seconds)

1. Pick any secret word and set it as `META_WEBHOOK_VERIFY_TOKEN`. Restart Postwell.
2. In the Meta app, open Webhooks. Use the Postwell Meta webhook URL and the same word.
3. Subscribe:
   - Page: `feed` and `messages`
   - Instagram: `comments`, `messages` and `mentions`
   - WhatsApp Business Account: `messages`

Without webhooks, Postwell still checks for new comments every 15 minutes.

### WhatsApp Business

1. In the Meta app, open WhatsApp > API Setup. Add and verify your business number.
2. In Meta Business settings, create a system user, give it your WhatsApp account, and generate a
   token with `whatsapp_business_messaging` and `whatsapp_business_management`.
3. In Postwell: Channels > WhatsApp. Paste the Phone number ID and the token.
4. Set up the webhook above.

WhatsApp lets you reply freely for 24 hours after the customer's last message. After that, the
platform only allows approved template messages, which Postwell does not send yet. WhatsApp is
inbox only in Postwell, not posting.

## Threads

1. In the same Meta developer dashboard, create an app with the **Threads API** use case.
2. Add the Postwell Threads redirect URL.
3. Copy the Threads app ID and secret into `THREADS_APP_ID` and `THREADS_APP_SECRET`.
4. Add yourself as a Threads tester in the app roles and accept the invite in the Threads app.

## X (Twitter)

1. In the [X developer portal](https://developer.x.com), create a project and app.
2. Under User authentication settings, turn on OAuth 2.0, type **Web App**, permissions
   **Read and write**, and add the Postwell X redirect URL.
3. Copy the OAuth 2.0 Client ID and Client Secret into `X_CLIENT_ID` and `X_CLIENT_SECRET`.

X limits how much the free API tier can post and read, and reading replies or mentions needs a
paid tier. Check the current limits before relying on it.

## LinkedIn

1. Create an app at [linkedin.com/developers](https://www.linkedin.com/developers/apps). It must
   be linked to a LinkedIn company page.
2. Add the products **Sign In with LinkedIn using OpenID Connect** and **Share on LinkedIn**.
3. In Auth, add the Postwell LinkedIn redirect URL. Copy the Client ID and secret into
   `LINKEDIN_CLIENT_ID` and `LINKEDIN_CLIENT_SECRET`.
4. To post as a company page, apply for the **Community Management API** and set
   `LINKEDIN_INCLUDE_ORGS=true`.

## TikTok

1. Create an app at [developers.tiktok.com](https://developers.tiktok.com).
2. Add **Login Kit** and **Content Posting API** (with Direct Post).
3. Add the Postwell TikTok redirect URL. Copy the client key and secret into `TIKTOK_CLIENT_KEY`
   and `TIKTOK_CLIENT_SECRET`.
4. TikTok must verify your domain for media links. Verify the domain of your file storage
   (`S3_PUBLIC_BASE_URL`).

Until TikTok audits your app, posts go up as private (only you can see them). TikTok has no
public API for reading comments, so TikTok comments don't appear in the inbox.

## YouTube

1. In [Google Cloud Console](https://console.cloud.google.com), create a project and turn on the
   **YouTube Data API v3**.
2. Set up the OAuth consent screen and add yourself as a test user.
3. Create an OAuth client of type **Web application** with the Postwell YouTube redirect URL.
4. Copy the client ID and secret into `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.

Google may lock uploads from unverified apps to private until the app passes an audit.

## Paystack (sales come in on their own)

1. In the Paystack dashboard, open Settings > API Keys & Webhooks.
2. Paste the Postwell Paystack webhook URL.
3. Set `PAYSTACK_SECRET_KEY` on the Postwell server so it can check that webhooks are real.

When a payment succeeds and covers the order total, Postwell marks the matching order as paid.
It finds the order by the Paystack reference saved on the order, or by `order_number` in the
payment metadata (add `workspace_id` too if you run more than one workspace). Payments that
match no order are ignored, so nothing is created by mistake.
