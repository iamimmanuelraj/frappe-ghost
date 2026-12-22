// Copyright (c) 2026, Immanuel Raj and contributors
// For license information, please see license.txt

// Presence's handlers for Frappe's Node realtime server (socketio_backend "node", the default).
//
// Frappe loads apps/<app>/realtime/handlers.js for every socket on a site where the
// app is installed, after its own handlers. The Python server loads the twin of this
// file, presence/realtime/handlers.py.
//
// Frappe's own doc_open and doc_close listeners send every viewer's name to everyone
// in the room. To keep hidden users off the wire, Presence takes those two events over
// on each socket: Frappe's listeners are removed and replaced with the ones below.
// Each viewer is then sent their own list, worked out on the web server by
// presence.api.realtime.viewer_lists, the same rules the Python server and the REST API
// use. If those rules can't be fetched, each viewer is sent only themselves: Presence
// fails closed.

const VIEWER_LISTS = "/api/method/presence.api.realtime.viewer_lists";
const TAKEN_OVER = ["doc_open", "doc_close"];

const open_doc_room = (doctype, docname) => "open_doc:" + doctype + "/" + docname;

function presence_handlers(socket) {
	for (const event of TAKEN_OVER) socket.removeAllListeners(event);

	// Kept apart from Frappe's socket.subscribed_documents, so Frappe's own
	// disconnect listener has nothing to announce.
	socket.presence_open_documents = [];

	socket.on("doc_open", (doctype, docname) => {
		const room = open_doc_room(doctype, docname);
		const join = socket.rooms.has(room)
			? Promise.resolve()
			: socket.has_permission(doctype, docname).then(() => socket.join(room));
		join.then(() => {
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
		const res = await socket.frappe_request(VIEWER_LISTS, {
			doctype,
			users: JSON.stringify(users),
		});
		if (!res.ok) throw new Error(`HTTP ${res.status}`);
		lists = (await res.json()).message || {};
	} catch (err) {
		console.warn(`presence: could not work out viewers for ${doctype} ${docname}`, err);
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
