// Copyright (c) 2026, Immanuel Raj and contributors
// For license information, please see license.txt
//
// Presence's live-viewer handlers for Frappe v15, attached by realtime/server.js to each
// socket on a site where Presence is installed, after Frappe's own handlers.
//
// Frappe's doc_open and doc_close listeners send every viewer's name to everyone in the
// room. Presence replaces those two listeners on the socket and sends each viewer their own
// list, worked out on the web server by presence.api.realtime.viewer_lists. If those rules
// can't be fetched, each viewer is sent only themselves: Presence fails closed.

const path = require("node:path");

const FRAPPE = path.resolve(__dirname, "../../frappe");
const { frappe_request } = require(path.join(FRAPPE, "realtime/utils"));

const VIEWER_LISTS = "/api/method/presence.api.realtime.viewer_lists";
const CAN_SUBSCRIBE = "/api/method/frappe.realtime.can_subscribe_doc";
const TAKEN_OVER = ["doc_open", "doc_close"];

const open_doc_room = (doctype, docname) => "open_doc:" + doctype + "/" + docname;

function presence_handlers(socket, get_secret) {
	for (const event of TAKEN_OVER) socket.removeAllListeners(event);

	// Kept apart from Frappe's socket.subscribed_documents, so Frappe's own
	// disconnect listener has nothing to announce.
	socket.presence_open_documents = [];
	socket.presence_secret = get_secret;

	socket.on("doc_open", (doctype, docname) => {
		if (!(doctype && docname)) return;
		const room = open_doc_room(doctype, docname);
		const join = socket.rooms.has(room)
			? Promise.resolve(true)
			: can_subscribe(socket, doctype, docname).then(
					(ok) => ok && socket.join(room) !== false
			  );
		join.then((ok) => {
			if (!ok) return;
			const known = socket.presence_open_documents.some(
				([dt, dn]) => dt === doctype && dn === docname
			);
			if (!known) socket.presence_open_documents.push([doctype, docname]);
			return notify_doc_viewers(socket, doctype, docname);
		});
	});

	socket.on("doc_close", (doctype, docname) => {
		socket.leave(open_doc_room(doctype, docname));
		socket.presence_open_documents = socket.presence_open_documents.filter(
			([dt, dn]) => !(dt === doctype && dn === docname)
		);
		notify_doc_viewers(socket, doctype, docname);
	});

	socket.on("disconnect", () => {
		for (const [doctype, docname] of socket.presence_open_documents) {
			notify_doc_viewers(socket, doctype, docname);
		}
	});
}

function can_subscribe(socket, doctype, docname) {
	const req = frappe_request(CAN_SUBSCRIBE, socket);
	if (!req) return Promise.resolve(false);
	return req
		.type("form")
		.query({ doctype, docname })
		.then((res) => res.status === 200)
		.catch(() => false);
}

async function notify_doc_viewers(socket, doctype, docname) {
	if (!(doctype && docname)) return;

	const room = open_doc_room(doctype, docname);
	const user_by_sid = new Map();
	for (const sid of socket.nsp.adapter.rooms.get(room) || []) {
		const peer = socket.nsp.sockets.get(sid);
		if (peer && peer.user) user_by_sid.set(sid, peer.user);
	}

	const users = [...new Set(user_by_sid.values())];
	// Same as Frappe: a lone viewer gets no update about themselves.
	if (users.length === 1 && users[0] === socket.user) return;

	let lists = {};
	try {
		const req = frappe_request(VIEWER_LISTS, socket);
		if (!req) throw new Error("no credentials on this socket");
		const res = await req
			.set("X-Presence-Realtime-Secret", socket.presence_secret() || "")
			.type("form")
			.query({ doctype, users: JSON.stringify(users) });
		lists = (res.body && res.body.message) || {};
	} catch (err) {
		console.warn(
			`presence: could not work out viewers for ${doctype} ${docname}`,
			err.message
		);
	}

	for (const [sid, user] of user_by_sid) {
		socket.nsp.to(sid).emit("doc_viewers", {
			doctype,
			docname,
			users: Array.isArray(lists[user]) ? lists[user] : [user],
		});
	}
}

module.exports = presence_handlers;
