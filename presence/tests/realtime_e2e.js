// Copyright (c) 2026, Immanuel Raj and contributors
// For license information, please see license.txt

// End-to-end check of the live viewer list against a running bench, on whichever
// realtime server it runs (Node or Python). Three raw Socket.IO clients, the same
// kind of connection Desk and the JS and React SDKs open, view one document while
// Presence Settings change. It fails if any client is ever sent a hidden user's name.
//
//   node presence/tests/realtime_e2e.js --site test_site \
//     --web http://127.0.0.1:8000 --socket http://127.0.0.1:9000 \
//     --client apps/frappe/node_modules/socket.io-client
//
// It changes Presence Settings on that site and leaves them switched off when done,
// so run it on a test site only.

const crypto = require("crypto");
const path = require("path");

const args = Object.fromEntries(
	process.argv
		.slice(2)
		.reduce(
			(pairs, arg, i, all) =>
				arg.startsWith("--") ? [...pairs, [arg.slice(2), all[i + 1]]] : pairs,
			[]
		)
);
const SITE = args.site || "test_site";
const WEB = args.web || "http://127.0.0.1:8000";
const SOCKET = args.socket || "http://127.0.0.1:9000";
const ADMIN_PASSWORD = args["admin-password"] || "admin";
const { io } = require(path.resolve(args.client || "apps/frappe/node_modules/socket.io-client"));

// The test users get a new random login on every run.
const TEST_USER_KEY = crypto.randomUUID().replaceAll("-", "") + "Aa1!";
const ALICE = "presence-e2e-alice@example.com";
const BOB = "presence-e2e-bob@example.com";
const CAROL = "presence-e2e-carol@example.com";
const AUDITOR_ROLE = "Presence E2E Auditor";
const EVERYONE = [ALICE, BOB, CAROL];

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const headers = (sid) => ({
	"Content-Type": "application/json",
	"X-Frappe-Site-Name": SITE,
	...(sid ? { Cookie: `sid=${sid}` } : {}),
});

async function login(usr, pwd) {
	const res = await fetch(`${WEB}/api/method/login`, {
		method: "POST",
		headers: headers(),
		body: JSON.stringify({ usr, pwd }),
	});
	if (!res.ok) throw new Error(`login ${usr}: HTTP ${res.status}`);
	return res.headers.get("set-cookie").match(/sid=([^;]+)/)[1];
}

async function call(sid, method, url, body) {
	const res = await fetch(`${WEB}${url}`, {
		method,
		headers: headers(sid),
		body: body ? JSON.stringify(body) : undefined,
	});
	const json = await res.json().catch(() => ({}));
	if (!res.ok)
		throw new Error(
			`${method} ${url}: HTTP ${res.status} ${JSON.stringify(json).slice(0, 300)}`
		);
	return json;
}

async function ensure(admin, doctype, name, doc) {
	const res = await fetch(
		`${WEB}/api/resource/${encodeURIComponent(doctype)}/${encodeURIComponent(name)}`,
		{ headers: headers(admin) }
	);
	if (res.ok) return;
	await call(admin, "POST", `/api/resource/${encodeURIComponent(doctype)}`, doc);
}

async function upsert_user(admin, email, roles) {
	const doc = {
		email,
		first_name: email.split("@")[0].replace("presence-e2e-", ""),
		new_password: TEST_USER_KEY,
		send_welcome_email: 0,
		user_type: "System User",
		roles: roles.map((role) => ({ role })),
	};
	const url = `/api/resource/User/${encodeURIComponent(email)}`;
	const exists = (await fetch(`${WEB}${url}`, { headers: headers(admin) })).ok;
	await call(admin, exists ? "PUT" : "POST", exists ? url : "/api/resource/User", doc);
}

const OFF = {
	enabled: 0,
	hide_live_viewers: 0,
	hide_view_history: 0,
	user_scope: "Everyone",
	users: [],
	doctype_scope: "All DocTypes",
	doctypes: [],
	schedule: "Always",
	from_time: null,
	to_time: null,
	from_datetime: null,
	to_datetime: null,
	exempt_roles: [],
	monday: 1,
	tuesday: 1,
	wednesday: 1,
	thursday: 1,
	friday: 1,
	saturday: 1,
	sunday: 1,
};

async function settings(admin, values) {
	await call(admin, "PUT", "/api/resource/Presence Settings/Presence Settings", {
		...OFF,
		...values,
	});
}

function connect(sid, user, wire) {
	return new Promise((resolve, reject) => {
		const socket = io(`${SOCKET}/${SITE}`, {
			transports: ["websocket"],
			forceNew: true,
			extraHeaders: { Cookie: `sid=${sid}`, Origin: WEB, "X-Frappe-Site-Name": SITE },
		});
		socket.presence_user = user;
		socket.last = null;
		socket.on("doc_viewers", (data) => {
			socket.last = data.users;
			wire.push({ to: user, users: data.users });
		});
		socket.on("connect", () => resolve(socket));
		socket.on("connect_error", reject);
	});
}

// The site's clock, read from the creation time of a document just made.
const site_time = (value) => new Date(value.replace(" ", "T"));
const hms = (d) => d.toTimeString().slice(0, 8);
const dt = (d) =>
	`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(
		d.getDate()
	).padStart(2, "0")} ${hms(d)}`;
const plus = (d, minutes) => new Date(d.getTime() + minutes * 60000);

(async () => {
	const admin = await login("Administrator", ADMIN_PASSWORD);
	await ensure(admin, "Role", AUDITOR_ROLE, { role_name: AUDITOR_ROLE, desk_access: 1 });
	for (const [email, roles] of [
		[ALICE, ["System Manager"]],
		[BOB, ["System Manager"]],
		[CAROL, ["System Manager", AUDITOR_ROLE]],
	]) {
		await upsert_user(admin, email, roles);
	}
	const created = (
		await call(admin, "POST", "/api/resource/Note", {
			title: `Presence e2e ${Date.now()}`,
			public: 1,
		})
	).data;
	const note = created.name;
	const sids = {
		[ALICE]: await login(ALICE, TEST_USER_KEY),
		[BOB]: await login(BOB, TEST_USER_KEY),
		[CAROL]: await login(CAROL, TEST_USER_KEY),
	};
	const now = site_time(created.creation);

	const cases = [
		["everything off", {}, { [ALICE]: EVERYONE, [BOB]: EVERYONE, [CAROL]: EVERYONE }],
		[
			"master switch off, live viewers on",
			{ hide_live_viewers: 1, user_scope: "Selected Users", users: [{ user: BOB }] },
			{ [ALICE]: EVERYONE, [BOB]: EVERYONE, [CAROL]: EVERYONE },
		],
		[
			"enabled, only view history on",
			{ enabled: 1, hide_view_history: 1 },
			{ [ALICE]: EVERYONE, [BOB]: EVERYONE, [CAROL]: EVERYONE },
		],
		[
			"hide Bob",
			{
				enabled: 1,
				hide_live_viewers: 1,
				user_scope: "Selected Users",
				users: [{ user: BOB }],
			},
			{ [ALICE]: [ALICE, CAROL], [BOB]: EVERYONE, [CAROL]: [ALICE, CAROL] },
		],
		[
			"hide Bob, auditors see everyone",
			{
				enabled: 1,
				hide_live_viewers: 1,
				user_scope: "Selected Users",
				users: [{ user: BOB }],
				exempt_roles: [{ role: AUDITOR_ROLE }],
			},
			{ [ALICE]: [ALICE, CAROL], [BOB]: EVERYONE, [CAROL]: EVERYONE },
		],
		[
			"hide everyone",
			{ enabled: 1, hide_live_viewers: 1 },
			{ [ALICE]: [ALICE], [BOB]: [BOB], [CAROL]: [CAROL] },
		],
		[
			"hide everyone except Alice",
			{
				enabled: 1,
				hide_live_viewers: 1,
				user_scope: "Everyone Except Selected Users",
				users: [{ user: ALICE }],
			},
			{ [ALICE]: [ALICE], [BOB]: [ALICE, BOB], [CAROL]: [ALICE, CAROL] },
		],
		[
			"hide Bob on ToDo only (this is a Note)",
			{
				enabled: 1,
				hide_live_viewers: 1,
				user_scope: "Selected Users",
				users: [{ user: BOB }],
				doctype_scope: "Selected DocTypes",
				doctypes: [{ document_type: "ToDo" }],
			},
			{ [ALICE]: EVERYONE, [BOB]: EVERYONE, [CAROL]: EVERYONE },
		],
		[
			"hide Bob on Note only",
			{
				enabled: 1,
				hide_live_viewers: 1,
				user_scope: "Selected Users",
				users: [{ user: BOB }],
				doctype_scope: "Selected DocTypes",
				doctypes: [{ document_type: "Note" }],
			},
			{ [ALICE]: [ALICE, CAROL], [BOB]: EVERYONE, [CAROL]: [ALICE, CAROL] },
		],
		[
			"hide Bob on all DocTypes except Note",
			{
				enabled: 1,
				hide_live_viewers: 1,
				user_scope: "Selected Users",
				users: [{ user: BOB }],
				doctype_scope: "All DocTypes Except Selected",
				doctypes: [{ document_type: "Note" }],
			},
			{ [ALICE]: EVERYONE, [BOB]: EVERYONE, [CAROL]: EVERYONE },
		],
	];
	// Every day is ticked, so these hold even when a window runs past midnight.
	{
		cases.push(
			[
				"hide Bob in a daily window around now",
				{
					enabled: 1,
					hide_live_viewers: 1,
					user_scope: "Selected Users",
					users: [{ user: BOB }],
					schedule: "Daily Time Window",
					from_time: hms(plus(now, -30)),
					to_time: hms(plus(now, 30)),
				},
				{ [ALICE]: [ALICE, CAROL], [BOB]: EVERYONE, [CAROL]: [ALICE, CAROL] },
			],
			[
				"hide Bob in a daily window later today",
				{
					enabled: 1,
					hide_live_viewers: 1,
					user_scope: "Selected Users",
					users: [{ user: BOB }],
					schedule: "Daily Time Window",
					from_time: hms(plus(now, 60)),
					to_time: hms(plus(now, 90)),
				},
				{ [ALICE]: EVERYONE, [BOB]: EVERYONE, [CAROL]: EVERYONE },
			],
			[
				"Bob's own window around now",
				{
					enabled: 1,
					hide_live_viewers: 1,
					user_scope: "Selected Users",
					users: [
						{
							user: BOB,
							own_window: 1,
							from_time: hms(plus(now, -30)),
							to_time: hms(plus(now, 30)),
						},
					],
				},
				{ [ALICE]: [ALICE, CAROL], [BOB]: EVERYONE, [CAROL]: [ALICE, CAROL] },
			],
			[
				"Bob's own window later today",
				{
					enabled: 1,
					hide_live_viewers: 1,
					user_scope: "Selected Users",
					users: [
						{
							user: BOB,
							own_window: 1,
							from_time: hms(plus(now, 60)),
							to_time: hms(plus(now, 90)),
						},
					],
				},
				{ [ALICE]: EVERYONE, [BOB]: EVERYONE, [CAROL]: EVERYONE },
			]
		);
	}
	cases.push(
		[
			"Bob's row carries times but Own Time Window is off",
			{
				enabled: 1,
				hide_live_viewers: 1,
				user_scope: "Selected Users",
				users: [
					{
						user: BOB,
						own_window: 0,
						from_time: hms(plus(now, 60)),
						to_time: hms(plus(now, 90)),
					},
				],
			},
			{ [ALICE]: [ALICE, CAROL], [BOB]: EVERYONE, [CAROL]: [ALICE, CAROL] },
		],
		[
			"hide Bob in a date range around now",
			{
				enabled: 1,
				hide_live_viewers: 1,
				user_scope: "Selected Users",
				users: [{ user: BOB }],
				schedule: "Date and Time Range",
				from_datetime: dt(plus(now, -60)),
				to_datetime: dt(plus(now, 60)),
			},
			{ [ALICE]: [ALICE, CAROL], [BOB]: EVERYONE, [CAROL]: [ALICE, CAROL] },
		],
		[
			"hide Bob in a date range that has ended",
			{
				enabled: 1,
				hide_live_viewers: 1,
				user_scope: "Selected Users",
				users: [{ user: BOB }],
				schedule: "Date and Time Range",
				from_datetime: dt(plus(now, -120)),
				to_datetime: dt(plus(now, -60)),
			},
			{ [ALICE]: EVERYONE, [BOB]: EVERYONE, [CAROL]: EVERYONE },
		]
	);

	const sort = (list) => [...list].sort();
	let failed = 0;
	for (const [label, values, expected] of cases) {
		await settings(admin, values);
		const wire = [];
		const sockets = {};
		for (const user of EVERYONE) {
			sockets[user] = await connect(sids[user], user, wire);
			sockets[user].emit("doc_open", "Note", note);
			await sleep(400);
		}
		await sleep(800);
		const problems = [];
		for (const user of EVERYONE) {
			const got = sockets[user].last;
			if (JSON.stringify(sort(got || [])) !== JSON.stringify(sort(expected[user]))) {
				problems.push(
					`${user} saw ${JSON.stringify(got)}, wanted ${JSON.stringify(expected[user])}`
				);
			}
		}
		// Nobody may ever have been sent a name their final list leaves out.
		for (const { to, users } of wire) {
			const leaked = users.filter((u) => !expected[to].includes(u));
			if (leaked.length)
				problems.push(`${to} was sent ${JSON.stringify(leaked)} at some point`);
		}
		// Bob leaves: the others are told, and still see no hidden names.
		sockets[BOB].emit("doc_close", "Note", note);
		await sleep(700);
		for (const user of [ALICE, CAROL]) {
			const want = expected[user].filter((u) => u !== BOB);
			if (
				JSON.stringify(sort(sockets[user].last || [])) !== JSON.stringify(sort(want)) &&
				want.length > 1
			) {
				problems.push(
					`after Bob closed, ${user} saw ${JSON.stringify(
						sockets[user].last
					)}, wanted ${JSON.stringify(want)}`
				);
			}
		}
		for (const s of Object.values(sockets)) s.close();
		await sleep(300);
		if (problems.length) {
			failed++;
			console.log(`FAIL  ${label}`);
			for (const p of problems) console.log(`      ${p}`);
		} else {
			console.log(`ok    ${label}`);
		}
	}
	// Everything else Frappe sends in realtime still arrives, with Presence on.
	{
		await settings(admin, { enabled: 1, hide_live_viewers: 1 });
		const wire = [];
		const socket = await connect(sids[ALICE], ALICE, wire);
		let updates = 0;
		socket.on("list_update", (data) => data && data.doctype === "Note" && updates++);
		socket.emit("doctype_subscribe", "Note");
		await sleep(800);
		const extra = (
			await call(admin, "POST", "/api/resource/Note", {
				title: "Presence e2e list update",
				public: 1,
			})
		).data.name;
		await sleep(1500);
		socket.close();
		await call(admin, "DELETE", `/api/resource/Note/${extra}`);
		if (updates > 0) {
			console.log("ok    other realtime events still arrive");
		} else {
			failed++;
			console.log("FAIL  other realtime events still arrive: no list_update reached Alice");
		}
	}

	await settings(admin, OFF);
	await call(admin, "DELETE", `/api/resource/Note/${note}`);
	console.log(`\n${cases.length + 1 - failed} of ${cases.length + 1} realtime cases passed`);
	process.exit(failed ? 1 : 0);
})().catch((err) => {
	console.error(err);
	process.exit(1);
});
