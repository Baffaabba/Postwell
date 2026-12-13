# Access keys and AI assistants

Postwell can be run with the help of an AI assistant. You give it an access key, and it works through the same API
as the web app, so it can never do more than the key allows.

## 1. Make a key

Go to **Settings > Access keys** (or **Admin console > Access keys**) and press **New access key**.

- **Read only**: can see posts, inbox, stats and sales.
- **Read and change**: can post, reply and edit in the workspaces you belong to.
- **Full admin**: everything, including the admin console. Only platform admins can make these.

You can also limit a key to one workspace and give it an end date. The key is shown once, so copy it then.

## 2. Connect your assistant

Postwell has a built-in MCP server at `/mcp`.

**Assistant apps that take a connector address:** add a custom connector (it may be called an MCP server) and paste
the address shown under your new key. It looks like this:

```
https://your-postwell-site/mcp/pw_xxxxxxxxxxxxxxxx
```

That address contains the key, so treat it like a password.

**Coding tools and apps that let you set a header:** use the plain address with the key as a header.

```
URL:     https://your-postwell-site/mcp
Header:  Authorization: Bearer pw_xxxxxxxxxxxxxxxx
```

Any MCP client that speaks HTTP works.

## 3. What the assistant can do

Named tools for the common jobs: list workspaces, channels, posts, inbox, orders and auto reply rules, create a post,
retry a post, reply in the inbox, read stats, change an order status, and the admin tools (overview, problems, users,
workspaces, settings, audit, run jobs).

Two general tools cover the rest: `list_endpoints` shows every API route, and `api_request` calls any of them.

## Safety

- Every change an assistant makes shows in the audit log as coming from an AI assistant.
- **Last used** on each key shows when and how it was used.
- Turn a key off at any time and it stops working straight away.
- Use the smallest scope that does the job, and a separate key for each assistant or script.

## Using a key in your own scripts

```
curl -H "Authorization: Bearer pw_xxxx" -H "X-Workspace-Id: 1" https://your-postwell-site/api/posts
```
