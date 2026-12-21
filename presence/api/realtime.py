# Copyright (c) 2026, Immanuel Raj and contributors
# For license information, please see license.txt

"""Called by Presence's realtime server for Frappe v15 (realtime/server.js).

The realtime server proves itself with a secret it shares with the web server
through Redis, and calls on behalf of a signed-in viewer."""

import hmac

import frappe
from frappe import _
from frappe.utils.background_jobs import get_redis_connection_without_auth

from presence import visibility

SECRET_KEY = "presence_realtime_secret"


def check_realtime_secret() -> None:
	provided = frappe.get_request_header("X-Presence-Realtime-Secret") or ""
	trusted = get_redis_connection_without_auth().get(SECRET_KEY)
	trusted = trusted.decode() if isinstance(trusted, bytes) else (trusted or "")
	if not provided or not trusted or not hmac.compare_digest(trusted.encode(), provided.encode()):
		raise frappe.PermissionError


@frappe.whitelist(methods=["GET", "POST"])
def session() -> dict:
	"""Lets the realtime server know whether Presence is installed on this site."""
	check_realtime_secret()
	return {"installed": "presence" in frappe.get_installed_apps()}


@frappe.whitelist(methods=["GET", "POST"])
def viewer_lists(doctype: str, users: str | list) -> dict:
	"""The viewers of a ``doctype`` document that each viewer may see."""
	check_realtime_secret()

	users = frappe.parse_json(users) if isinstance(users, str) else users
	if not isinstance(users, list) or not all(isinstance(u, str) for u in users):
		frappe.throw(_("users must be a list of user names"), frappe.ValidationError)

	return visibility.visible_viewers(doctype, users, users)
