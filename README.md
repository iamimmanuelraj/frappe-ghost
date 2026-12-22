<div align="center">
	<img src="presence/public/images/presence-logo.svg" height="80" alt="Presence logo">
	<h1>Presence</h1>
	<p>Control who shows up as viewing a document in Frappe.</p>
	<p>
		<a href="https://github.com/iamimmanuelraj/presence/actions/workflows/ci.yml"><img src="https://github.com/iamimmanuelraj/presence/actions/workflows/ci.yml/badge.svg?branch=version-15" alt="CI"></a>
		<img src="https://img.shields.io/badge/Frappe-v15-0089FF" alt="Frappe v15">
		<img src="https://img.shields.io/badge/license-AGPL--3.0-blue" alt="License: AGPL-3.0">
	</p>
</div>

Frappe shows the people who are looking at a form as avatars at the top of it, and keeps a View Log of who opened which document. Presence lets a System Manager hide chosen users from both, on chosen DocTypes, at chosen times.

The hiding happens on the server, so it holds however a document is reached: Desk, the [Frappe JS SDK](https://github.com/frappe/frappe-js-sdk), the [Frappe React SDK](https://github.com/The-Commit-Company/frappe-react-sdk), the REST and RPC API, or a raw Socket.IO connection.

## Features

Every feature has its own switch, and every rule can be combined with every other.

| Feature | What it hides |
|---|---|
| **Live Viewers** | Hidden users are left out of the "who's viewing" avatars on every other viewer's screen. The name never reaches their browser. |
| **View History** | Views by hidden users are not kept in View Log, so they never appear in a form's view history, the View Log list, reports or the API. |

Each feature applies to the users, DocTypes and times you choose:

| Setting | Options |
|---|---|
| **Who to Hide** | Everyone, Selected Users, or Everyone Except Selected Users |
| **Where to Hide** | All DocTypes, Selected DocTypes, or All DocTypes Except Selected |
| **When to Hide** | Always, a Daily Time Window on chosen weekdays, or a Date and Time Range |
| **Per-user windows** | With Selected Users, tick Own Time Window on a row to give that user their own From and To time, for example "hide Bob from 13:00 to 14:00 on weekdays" |
| **Exceptions** | Roles That Can See Hidden Users still see everyone in the live viewer list |

A user is hidden when Presence is enabled, the feature is on, and the user, the DocType and the moment are all in scope. Everyone always sees themselves.

Daily windows use the system time zone from System Settings. A window whose end is before its start runs past midnight and belongs to the day it starts on: 22:00 to 06:00 on Monday covers Monday night and Tuesday morning.

## Installation

This is the Frappe v15 line of Presence (15.x, branch `version-15`). For Frappe v16, use the `version-16` branch. Both lines have the same features.

```bash
cd ~/frappe-bench
bench get-app https://github.com/iamimmanuelraj/presence --branch version-15
bench --site your-site install-app presence
```

Then open **Presence Settings** from the apps screen or the awesomebar.

### Run Presence's realtime server (needed for Live Viewers)

Frappe v15's realtime server loads no app code, so Presence ships its own: `apps/presence/realtime/server.js`. It starts the same server from Frappe's own parts and adds Presence's handlers. Run it in place of `apps/frappe/socketio.js`. That is one line, in one of two places:

**Development** (`bench start`): in the bench's `Procfile`, change the `socketio` line to

```
socketio: /usr/bin/env node apps/presence/realtime/server.js
```

**Production** (supervisor): in `config/supervisor.conf`, under `[program:frappe-bench-node-socketio]`, change the `command` line to

```
command=/usr/bin/node /home/frappe/frappe-bench/apps/presence/realtime/server.js
```

then run `sudo supervisorctl reread && sudo supervisorctl update`. Adjust the bench path and the node path to yours.

The realtime log then says `Realtime service (with Presence) listening`. Sites on the bench without Presence installed keep Frappe's exact behaviour, so one server serves every site.

`bench setup procfile` and `bench setup supervisor` rewrite these files, so make the change again after running either. Without this step, View History and every setting still work, but live viewers are not hidden.

## Setting it up

1. Tick **Enable Presence**.
2. Under **What to Hide**, switch on **Live Viewers**, **View History** or both.
3. Under **Who to Hide**, pick Everyone, Selected Users or Everyone Except Selected Users, and add users if needed.
4. Under **Where to Hide**, keep All DocTypes or narrow it to some.
5. Under **When to Hide**, keep Always or set a daily window or a date range.
6. Under **Exceptions**, add any roles that should still see everyone, such as an auditor role.

Changes apply straight away. A viewer list already on screen updates the next time someone opens or closes that document.

### Examples

| Goal | Settings |
|---|---|
| Managers can review salary slips without anyone seeing them | Live Viewers and View History on, Selected Users: the managers, Selected DocTypes: Salary Slip |
| Nobody sees anyone else on any form | Live Viewers on, Everyone, All DocTypes |
| Support staff are the only ones ever shown | Live Viewers on, Everyone Except Selected Users: the support staff |
| Hide everyone outside office hours | Live Viewers on, Everyone, Daily Time Window 18:00 to 09:00, Monday to Friday |
| Hide an auditor during the audit week only | Selected Users: the auditor, Date and Time Range for that week |

## How it works

All rules live in one place, `presence/visibility.py`, and every route asks it.

- **Live Viewers.** Frappe sends the viewer list from its realtime server when someone opens or closes a form. Presence's realtime server (`realtime/server.js`) is built from Frappe's own authentication, handlers and Redis bridge, and replaces Frappe's `doc_open` and `doc_close` listeners on each socket of a Presence site (`realtime/presence_handlers.js`). Each viewer is sent their own list, worked out on the web server. The two share a secret through Redis, so Presence's realtime endpoints answer only that server. Sites without Presence keep Frappe's exact behaviour. If Presence can't read its rules, each viewer is sent only themselves.
- **View History.** A `View Log` `after_insert` hook removes the entry when its viewer is hidden, judged at the moment of the view. This covers Frappe's deferred inserts too. No Deleted Document copy is kept, and the realtime list update that would name the viewer is not sent.
- **For your own apps.** `presence.api.get_my_status` tells a signed-in user whether they are hidden right now, for each feature, so an SDK app can show a "you're hidden" badge.

Apart from its realtime server, Presence uses only Frappe's documented extension points: DocTypes, `doc_events` and `add_to_apps_screen`. It overrides none of Desk's JavaScript and patches nothing in Frappe's code.

## What Presence doesn't hide

- Edits. Who changed a document stays in its version history and timeline, as an audit trail should.
- The `_seen` marker on DocTypes with **Track Seen** turned on. Frappe has no hook for it. If that matters, turn off Track Seen for the DocType in Customize Form.
- What a System Manager can read in the database, logs or backups.

## Moving from Ghost

Presence was called Ghost until it was renamed. Frappe can't rename an installed app, so a site moves over like this:

```bash
bench get-app https://github.com/iamimmanuelraj/presence --branch version-15
bench --site your-site install-app presence   # copies Ghost's settings
bench --site your-site uninstall-app ghost
bench remove-app ghost
```

Then point the realtime line in your `Procfile` or supervisor config at `apps/presence/realtime/server.js` in place of `apps/ghost/realtime/server.js`, as in [Run Presence's realtime server](#run-presences-realtime-server-needed-for-live-viewers), and restart.

Installing Presence copies Ghost's settings into Presence Settings while Ghost is still installed. It reads both Ghost 15.x and Ghost 0.x settings and never changes Ghost's own data. Ghost 0.x could hide "everyone on these DocTypes plus these users everywhere" at once; Presence rules intersect, so in that case only the DocType rule is carried over and the install prints a note. Check Presence Settings before you uninstall Ghost.

To copy Ghost's settings again later, while Ghost is still installed, run `bench --site your-site execute presence.install.import_from_ghost --kwargs "{'force': True}"`.

## Tests

Presence is meant to be relied on, so it is tested hard:

- **Every combination of settings**: 2 × 2 × 2 × 3 × 3 × 3 × 2 settings for 2 features, 2 users, 2 DocTypes and 5 moments, 11,520 checks against a hand-written truth table.
- **Time windows**: boundaries, overnight windows, weekdays, whole-day windows, open-ended ranges and per-user windows.
- **Every route for View History**: Desk's form load, the deferred insert, `/api/resource`, `frappe.client.get_list`, `frappe.client.get_count` and the realtime list update.
- **Live viewers end to end**: `presence/tests/realtime_e2e.js` opens one document with three real Socket.IO clients through 17 scenarios on Presence's realtime server, and checks that Frappe's other realtime events still arrive. It fails if any client is ever sent a hidden user's name.
- **Settings validation and permissions**, and the realtime endpoint's guards.

```bash
bench --site test_site set-config allow_tests true
bench --site test_site run-tests --app presence

# with the bench running Presence's realtime server (see above), on a test site:
node apps/presence/presence/tests/realtime_e2e.js --site test_site \
	--client apps/frappe/node_modules/socket.io-client
```

CI runs all of this on every pull request, plus the Frappe Marketplace's own Semgrep rules. (The Marketplace lists apps for Frappe 16 and later only, so it lists the v16 line.)

## Contributing

This app uses `pre-commit` for formatting and linting:

```bash
cd apps/presence
pre-commit install
```

It runs ruff, eslint and prettier.

## License

AGPL-3.0. See [license.txt](license.txt).

## Privacy and terms

Presence keeps its data in your own site and sends nothing out. See the [privacy policy](PRIVACY.md) and the [terms of service](TERMS.md).
