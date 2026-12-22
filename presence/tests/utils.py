# Copyright (c) 2026, Immanuel Raj and contributors
# For license information, please see license.txt

import frappe

ROLE = "Presence Test Role"
AUDITOR_ROLE = "Presence Test Auditor"
TRACKED_DOCTYPE = "Presence Test Note"
UNTRACKED_DOCTYPE = "Presence Test Task"


def make_user(email: str, roles: tuple[str, ...] = (ROLE,)) -> str:
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": email.split("@")[0],
				"send_welcome_email": 0,
				"user_type": "System User",
				"roles": [{"role": r} for r in roles],
			}
		).insert(ignore_permissions=True)
	return email


def make_role(name: str) -> str:
	if not frappe.db.exists("Role", name):
		frappe.get_doc({"doctype": "Role", "role_name": name, "desk_access": 1}).insert(
			ignore_permissions=True
		)
	return name


def make_doctype(name: str) -> str:
	"""A custom DocType that keeps View Log entries, readable by ROLE."""
	if not frappe.db.exists("DocType", name):
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": name,
				"module": "Presence",
				"custom": 1,
				"track_views": 1,
				"autoname": "hash",
				"fields": [{"fieldname": "title", "fieldtype": "Data", "label": "Title"}],
				"permissions": [
					{"role": "System Manager", "read": 1, "write": 1, "create": 1, "delete": 1},
					{"role": ROLE, "read": 1, "write": 1, "create": 1},
				],
			}
		).insert(ignore_permissions=True)
	return name


def set_settings(**values) -> None:
	"""Replace Presence Settings with ``values`` on top of everything switched off."""
	doc = frappe.get_doc("Presence Settings")
	doc.update(
		{
			"enabled": 0,
			"hide_live_viewers": 0,
			"hide_view_history": 0,
			"user_scope": "Everyone",
			"users": [],
			"doctype_scope": "All DocTypes",
			"doctypes": [],
			"schedule": "Always",
			"from_time": None,
			"to_time": None,
			"from_datetime": None,
			"to_datetime": None,
			"exempt_roles": [],
			**dict.fromkeys(
				("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"), 1
			),
		}
	)
	doc.update(values)
	# Set each row's values as given, including empty ones, over any defaults
	# Frappe filled in when the row was made.
	for table in ("users", "doctypes", "exempt_roles"):
		for row, given in zip(doc.get(table), values.get(table) or [], strict=False):
			for field, value in given.items():
				row.set(field, value)
	doc.save(ignore_permissions=True)
