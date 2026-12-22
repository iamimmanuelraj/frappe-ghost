<div align="center">
	<img src="presence/public/images/presence-logo.svg" height="80" alt="Presence logo">
	<h1>Presence</h1>
	<p>Control who shows up as viewing a document in Frappe.</p>
	<p>
		<a href="https://github.com/iamimmanuelraj/presence/actions/workflows/ci.yml"><img src="https://github.com/iamimmanuelraj/presence/actions/workflows/ci.yml/badge.svg?branch=version-16" alt="CI"></a>
		<img src="https://img.shields.io/badge/Frappe-v16-0089FF" alt="Frappe v16">
		<img src="https://img.shields.io/badge/license-AGPL--3.0-blue" alt="License: AGPL-3.0">
	</p>
</div>

Frappe shows the people who are looking at a form as avatars at the top of it, and keeps a View Log of who opened which document. Presence lets a System Manager hide chosen users from both, on chosen DocTypes, at chosen times.

The hiding happens on the server, so it holds however a document is reached: Desk, the [Frappe JS SDK](https://github.com/frappe/frappe-js-sdk), the [Frappe React SDK](https://github.com/The-Commit-Company/frappe-react-sdk), the REST and RPC API, or a raw Socket.IO connection.

<p align="center">
	<a href="https://www.youtube.com/watch?v=rzdPWiK3wkg"><img src="https://github.com/iamimmanuelraj/presence/raw/develop/docs/videos/presence-launch-readme.jpg" width="720" alt="Watch the Presence launch video (23 seconds)"></a>
	<br>
	<a href="https://github.com/iamimmanuelraj/presence/tree/develop/docs/videos">More videos: a demo, an intro, a feature showcase and a vertical teaser</a>
</p>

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

Presence needs Frappe v16. It works with both of Frappe's realtime servers (Node, the default, and Python), and is tested on MariaDB and SQLite sites.

```bash
cd ~/frappe-bench
bench get-app https://github.com/iamimmanuelraj/presence --branch version-16
bench --site your-site install-app presence
bench restart
```

Restart the realtime server after installing or updating Presence, so it loads Presence's handlers: `bench restart` in production, or restart `bench socketio` in development.

Then open **Presence Settings** from the apps screen or the awesomebar.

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

- **Live Viewers.** Frappe sends the viewer list from its realtime server when someone opens or closes a form. Presence takes over Frappe's `doc_open` and `doc_close` realtime events through Frappe's own per-app realtime extension point: `realtime/handlers.js` for the Node server and `presence/realtime/handlers.py` for the Python server. Each viewer is sent their own list. On a bench that serves several sites, sites without Presence keep Frappe's exact behaviour. If Presence can't read its rules, each viewer is sent only themselves.
- **View History.** A `View Log` `after_insert` hook removes the entry when its viewer is hidden, judged at the moment of the view. This covers Frappe's deferred inserts too. No Deleted Document copy is kept, and the realtime list update that would name the viewer is not sent.
- **For your own apps.** `presence.api.get_my_status` tells a signed-in user whether they are hidden right now, for each feature, so an SDK app can show a "you're hidden" badge.

Apart from that realtime takeover, Presence uses only Frappe's documented extension points: DocTypes, `doc_events` and `add_to_apps_screen`. It overrides none of Desk's JavaScript and patches nothing in Frappe's code.

## What Presence doesn't hide

- Edits. Who changed a document stays in its version history and timeline, as an audit trail should.
- The `_seen` marker on DocTypes with **Track Seen** turned on. Frappe has no hook for it. If that matters, turn off Track Seen for the DocType in Customize Form.
- What a System Manager can read in the database, logs or backups.

## Moving from Ghost

Presence was called Ghost until it was renamed. Frappe can't rename an installed app, so a site moves over in three steps:

```bash
bench get-app https://github.com/iamimmanuelraj/presence --branch version-16
bench --site your-site install-app presence   # copies Ghost's settings
bench --site your-site uninstall-app ghost
bench remove-app ghost
bench restart
```

Installing Presence copies Ghost's settings into Presence Settings while Ghost is still installed. It reads both Ghost 16.x and Ghost 0.x settings and never changes Ghost's own data. Ghost 0.x could hide "everyone on these DocTypes plus these users everywhere" at once; Presence rules intersect, so in that case only the DocType rule is carried over and the install prints a note. Check Presence Settings before you uninstall Ghost.

Remove Ghost from the bench before you restart, because both apps take over the same realtime events. To copy Ghost's settings again later, while Ghost is still installed, run `bench --site your-site execute presence.install.import_from_ghost --kwargs "{'force': True}"`.

## Tests

Presence is meant to be relied on, so it is tested hard:

- **Every combination of settings**: 2 × 2 × 2 × 3 × 3 × 3 × 2 settings for 2 features, 2 users, 2 DocTypes and 5 moments, 11,520 checks against a hand-written truth table.
- **Time windows**: boundaries, overnight windows, weekdays, whole-day windows, open-ended ranges and per-user windows.
- **Every route for View History**: Desk's form load, the deferred insert, `/api/resource`, `frappe.client.get_list`, `frappe.client.get_count` and the realtime list update.
- **Live viewers end to end**: `presence/tests/realtime_e2e.js` opens one document with three real Socket.IO clients through 17 scenarios on both the Node and the Python realtime servers, and checks that Frappe's other realtime events still arrive. It fails if any client is ever sent a hidden user's name.
- **Settings validation and permissions**, and the realtime endpoint's guards.

```bash
bench --site test_site set-config allow_tests true
bench --site test_site run-tests --app presence

# with the bench running (bench start), on a test site:
node apps/presence/presence/tests/realtime_e2e.js --site test_site \
	--client apps/frappe/node_modules/socket.io-client
```

CI runs all of this on every pull request, plus the Frappe Marketplace's own Semgrep rules.

## Releasing

Each Frappe line has its own branch and version: `version-16` ships 16.x and `version-15` ships 15.x. The version lives in `presence/__init__.py`, and it is what `bench version` and the installed apps list show.

1. Optionally add notes in `.github/release-notes/v<version>.md` on `develop`. Without them, the notes are generated from the commits.
2. In the Actions tab, open **Release**, press **Run workflow**, pick the branch and the version: **patch** (16.0.0 to 16.0.1), **minor** (16.0.0 to 16.1.0), **keep** to release the version already set, or an exact version. Tick **latest** only for the newest Frappe line. Tick **dry run** to see what would happen without changing anything.

The workflow commits the new version to the release branch (and to `develop` when it carries the same line), tags that commit and publishes the GitHub release, so the app, the tag and the release always show the same version. It stops if that version was already released.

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
