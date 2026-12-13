# Admin console

The admin console is for whoever runs the Postwell server. Open it from **Admin console** at the bottom of the menu.
Only platform admins see it.

## Who is a platform admin

- If `ADMIN_EMAILS` is set, anyone who signs up with one of those emails becomes an admin.
- If it is not set, the first account on the server becomes the admin.
- An admin can make other people admins from **Users**.

## What you can do

| Section | What it covers |
| --- | --- |
| Overview | Totals for users, workspaces, channels, posts, inbox and sales, plus a 30 day chart |
| Users | Search, add, edit, turn off, make admin, reset a password, delete |
| Workspaces | Change name and plan, suspend, add private notes, manage members, delete |
| Channels | Every connected account on the server, with errors and keys that end soon. Turn off, sync or remove |
| Posts | Every post on the server. Retry failed ones, stop scheduled ones, delete |
| Problems | Failed posts, failed replies and channels that need a look, in one place |
| Sales | Orders across all workspaces, with CSV exports of orders and contacts |
| Access keys | Your own keys, and every key on the server so you can turn any off |
| Audit log | Every admin action, who did it and whether it came from the web, a key or an AI assistant |
| Settings | Sign-up on or off, allowed email domains, limits, plans, announcement banner, maintenance mode |
| System | Database, storage, background jobs, which platform app keys are set, and a button to run jobs now |

## Things to know

- **Suspending** a workspace stops its members from using it and stops its posts and syncing. Nothing is deleted.
- **Maintenance mode** lets people look around but blocks every change, except for admins.
- **Limits** set to 0 mean no limit. Admins are not held to them.
- **Exports** are CSV files you can open in Excel or Google Sheets.
- Deleting a user or a workspace can't be undone. The console asks you to type the email or name first.

## API

Everything in the console is also in the API under `/api/admin`. See `/docs` on your server for the full list.
