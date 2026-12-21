# Copyright (c) 2026, Immanuel Raj and contributors
# For license information, please see license.txt

"""Carry settings over from Ghost 0.x (Frappe v15) and remove its old child DocTypes.

0.x kept: a global switch, a DocType list and a users list, each with an
"invert" checkbox. They map onto 1.0 like this:

- global switch on: hide everyone's live presence everywhere
- DocType list: hide everyone on those DocTypes (or on all others, if inverted)
- users list: hide those users (or everyone else, if inverted) everywhere

0.x could combine a DocType list and a users list as "everyone on these
DocTypes, plus these users everywhere". 1.0 rules intersect instead, so in that
case only the DocType list is carried over and a note is printed."""

import frappe

OLD_TABLES = {"DocType List": "doctype_list", "User List": "users_list"}
OLD_FIELDS = (
	"hide_document_viewers_globally",
	"invert_doctype_list_selection",
	"invert_users_list_selection",
)


def execute():
	singles = frappe.qb.DocType("Singles")
	old = frappe._dict(
		frappe.qb.from_(singles)
		.select(singles.field, singles.value)
		.where((singles.doctype == "Ghost Settings") & singles.field.isin(OLD_FIELDS))
		.run()
	)
	# Rows that point at a DocType or user that no longer exists are dropped.
	doctypes = [
		d for d in old_rows("DocType List", OLD_TABLES["DocType List"]) if frappe.db.exists("DocType", d)
	]
	users = [u for u in old_rows("User List", OLD_TABLES["User List"]) if frappe.db.exists("User", u)]

	settings = frappe.get_single("Ghost Settings")
	if frappe.utils.cint(old.get("hide_document_viewers_globally")):
		settings.update({"enabled": 1, "hide_live_viewers": 1})
	elif doctypes:
		settings.update({"enabled": 1, "hide_live_viewers": 1})
		settings.doctype_scope = (
			"All DocTypes Except Selected"
			if frappe.utils.cint(old.get("invert_doctype_list_selection"))
			else "Selected DocTypes"
		)
		for name in doctypes:
			settings.append("doctypes", {"document_type": name})
		if users:
			print(
				"Ghost: 0.x hid everyone on some DocTypes and some users everywhere. "
				"Only the DocType rule was carried over; review Ghost Settings."
			)
	elif users:
		settings.update({"enabled": 1, "hide_live_viewers": 1})
		settings.user_scope = (
			"Everyone Except Selected Users"
			if frappe.utils.cint(old.get("invert_users_list_selection"))
			else "Selected Users"
		)
		for name in users:
			settings.append("users", {"user": name})

	if settings.enabled:
		settings.flags.ignore_mandatory = True
		settings.save(ignore_permissions=True)

	frappe.db.delete(
		"Singles",
		{
			"doctype": "Ghost Settings",
			"field": ("in", OLD_FIELDS),
		},
	)
	for doctype in OLD_TABLES:
		if frappe.db.get_value("DocType", doctype, "module") == "Ghost":
			frappe.delete_doc("DocType", doctype, force=True, ignore_missing=True)


def old_rows(doctype: str, field: str) -> list[str]:
	if not frappe.db.table_exists(doctype):
		return []
	table = frappe.qb.DocType(doctype)
	rows = (
		frappe.qb.from_(table)
		.select(table[field])
		.where(table.parent == "Ghost Settings")
		.orderby(table.idx)
		.run(pluck=True)
	)
	return [r for r in rows if r]
