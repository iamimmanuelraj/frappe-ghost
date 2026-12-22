# Copyright (c) 2026, Immanuel Raj and contributors
# For license information, please see license.txt

"""Called by Frappe's Node realtime server, through Presence's realtime/handlers.js.

The Python realtime server works out the same lists in-process (see
presence/realtime/handlers.py), so both servers share one set of rules."""

import hmac

import frappe
from frappe import _
from frappe.realtime import get_socketio_secret

from presence import visibility


@frappe.whitelist(methods=["GET", "POST"])
def viewer_lists(doctype: str, users: str | list) -> dict:
	"""The viewers of a ``doctype`` document that each viewer may see.

	Only the realtime server may call this, on behalf of a signed-in viewer: it
	proves itself with the shared socket secret, as it does for
	frappe.realtime.get_user_info. Without both, the realtime server sends each
	viewer only themselves."""
	provided = frappe.get_request_header("X-Frappe-Socket-Secret") or ""
	trusted = get_socketio_secret()
	if not provided or not hmac.compare_digest(trusted.encode(), provided.encode()):
		raise frappe.PermissionError

	users = frappe.parse_json(users) if isinstance(users, str) else users
	if not isinstance(users, list) or not all(isinstance(u, str) for u in users):
		frappe.throw(_("users must be a list of user names"), frappe.ValidationError)

	return visibility.visible_viewers(doctype, users, users)
