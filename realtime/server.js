// Copyright (c) 2026, Immanuel Raj and contributors
// For license information, please see license.txt
//
// Presence's realtime server for Frappe v15.
//
// Frappe v15's realtime server (apps/frappe/socketio.js) loads no app code, so there is
// no place for an app to filter the live "who's viewing" list. This file starts the
// same server, built from Frappe's own pieces (its authentication, its handlers, its
// Redis bridge), and adds Presence's handlers on sites where Presence is installed. Sites
// without Presence get Frappe's exact behaviour.
//
// Run it in place of apps/frappe/socketio.js, from the bench directory:
//
//     node apps/presence/realtime/server.js
//
// The server wiring below follows apps/frappe/realtime/index.js (MIT licensed,
// Copyright (c) Frappe Technologies) so that everything else keeps working as before.

const path = require("node:path");
const http = require("node:http");
const crypto = require("node:crypto");

const FRAPPE = path.resolve(__dirname, "../../frappe");
const from_frappe = (name) => require(require.resolve(name, { paths: [FRAPPE] }));

const { Server } = from_frappe("socket.io");
const { get_conf, get_redis_subscriber } = require(path.join(FRAPPE, "node_utils"));
const authenticate = require(path.join(FRAPPE, "realtime/middlewares/authenticate"));
const frappe_handlers = require(path.join(FRAPPE, "realtime/handlers/frappe_handlers"));
const { frappe_request } = require(path.join(FRAPPE, "realtime/utils"));
const presence_handlers = require("./presence_handlers");

const conf = get_conf();
const SECRET_KEY = "presence_realtime_secret";

const server = http.createServer();
const io = new Server(server, {
	cors: { origin: true, credentials: true },
	cleanupEmptyChildNamespaces: true,
});

// One namespace per site, validated by Frappe's authentication middleware.
const realtime = io.of(/^\/.*$/);
realtime.use(authenticate);
realtime.use(presence_session);

realtime.on("connection", (socket) => {
	frappe_handlers(realtime, socket);
	if (socket.presence) presence_handlers(socket, () => secret);

	// esbuild "open in editor" on error
	socket.on("open_in_editor", async (data) => {
		await subscriber.connect();
		subscriber.publish("open_in_editor", JSON.stringify(data));
	});
});

// Shared with the web server through Redis, so Presence's endpoints only answer this server.
let secret = null;
async function load_secret() {
	const client = get_redis_subscriber("redis_queue");
	await client.connect();
	await client.set(SECRET_KEY, crypto.randomBytes(32).toString("hex"), { NX: true });
	secret = await client.get(SECRET_KEY);
	await client.quit();
}

// Is Presence installed on this socket's site? Asked once per connection. Only a site
// that answers that it isn't gets Frappe's plain behaviour; any other failure keeps
// Presence's filtering on, so it fails closed.
function presence_session(socket, next) {
	socket.presence = true;
	const req = frappe_request("/api/method/presence.api.realtime.session", socket);
	if (!req) return next();
	req.set("X-Presence-Realtime-Secret", secret || "")
		.type("form")
		.then((res) => {
			socket.presence = !(
				res.body &&
				res.body.message &&
				res.body.message.installed === false
			);
		})
		.catch((err) => {
			if (err.status === 404) socket.presence = false;
		})
		.finally(() => next());
}

// Events published by Python through Redis.
const subscriber = get_redis_subscriber();

(async () => {
	await load_secret();
	await subscriber.connect();
	subscriber.subscribe("events", (message) => {
		message = JSON.parse(message);
		const namespace = "/" + message.namespace;
		if (message.room) {
			io.of(namespace).to(message.room).emit(message.event, message.message);
		} else {
			// To every site: only used for things like build events.
			realtime.emit(message.event, message.message);
		}
	});

	const uds = conf.socketio_uds;
	const port = conf.socketio_port;
	server.listen(uds || port, () => {
		if (uds) {
			console.log(`Realtime service (with Presence) listening on UDS: ${uds}`);
		} else {
			console.log(`Realtime service (with Presence) listening on: ws://0.0.0.0:${port}`);
		}
	});
})();
