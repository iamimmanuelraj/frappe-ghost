# Copyright (c) 2026, Immanuel Raj and contributors
# For license information, please see license.txt

"""Bring settings over from the Ghost app, which Presence replaces.

Presence was called Ghost before it was renamed. Frappe can't rename an
installed app, so a site moves by installing Presence next to Ghost, which
copies Ghost's settings here, and then uninstalling Ghost. This module only
reads Ghost's data; it never changes or removes it.

Two Ghost layouts are understood:

- Ghost 16.x and 15.x pre-releases: the same settings as Presence under
  "Ghost Settings", with "Ghost User", "Ghost DocType" and "Ghost Role" rows.
  They are copied as they are.
- Ghost 0.x: a global switch, a DocType list and a users list, each with an
  "invert" checkbox. They map onto Presence like this:
  global switch on: hide everyone's live presence everywhere;
  DocType list: hide everyone on those DocTypes (or on all others, if inverted);
  users list: hide those users (or everyone else, if inverted) everywhere.
  0.x could combine a DocType list and a users list as "everyone on these
  DocTypes, plus these users everywhere". Presence rules intersect instead, so in
  that case only the DocType list is carried over and a note is printed.

Rows that point at a user, DocType or role that no longer exists are dropped."""

import frappe
from frappe.utils import cint, flt

GHOST_SETTINGS = "Ghost Settings"
SETTINGS = "Presence Settings"

# Ghost 16.x / 15.x child tables: (Ghost DocType, field in settings, link field)
GHOST_TABLES = (
	("Ghost User", "users", "user"),
	("Ghost DocType", "doctypes", "document_type"),
	("Ghost Role", "exempt_roles", "role"),
)
LINKS = {"user": "User", "document_type": "DocType", "role": "Role"}
ROW_FIELDS = {"users": ("user", "own_window", "from_time", "to_time")}

# Ghost 0.x
OLD_FIELDS = (
	"hide_document_viewers_globally",
	"invert_doctype_list_selection",
	"invert_users_list_selection",
)
OLD_TABLES = (("DocType List", "doctype_list", "DocType"), ("User List", "users_list", "User"))


def after_install():
	import_from_ghost()


def import_from_ghost(force: bool = False) -> bool:
	"""Copy Ghost's settings into Presence Settings. Returns True when something was copied.

	Runs on install. To run it again later, while Ghost is still installed:
	``bench --site <site> execute presence.install.import_from_ghost --kwargs "{'force': True}"``
	"""
	ghost = ghost_singles()
	if not ghost:
		return False

	settings = frappe.get_single(SETTINGS)
	if settings.enabled and not force:
		print("Presence: Presence Settings are already set up, so Ghost's settings were not copied.")
		return False

	if "enabled" in ghost:
		copied = copy_current(settings, ghost)
	else:
		copied = copy_v0(settings, ghost)

	if copied:
		settings.flags.ignore_mandatory = True
		settings.save(ignore_permissions=True)
		print("Presence: copied Ghost's settings. Review Presence Settings, then uninstall Ghost.")
	return copied


def ghost_singles() -> dict:
	singles = frappe.qb.DocType("Singles")
	return frappe._dict(
		frappe.qb.from_(singles)
		.select(singles.field, singles.value)
		.where(singles.doctype == GHOST_SETTINGS)
		.run()
	)


def copy_current(settings, ghost: dict) -> bool:
	"""Ghost 16.x / 15.x: same fields, same rows."""
	meta = frappe.get_meta(SETTINGS)
	for df in meta.fields:
		if df.fieldtype in frappe.model.table_fields or df.fieldname not in ghost:
			continue
		settings.set(df.fieldname, typed(df.fieldtype, ghost[df.fieldname]))

	for ghost_doctype, table_field, link in GHOST_TABLES:
		settings.set(table_field, [])
		fields = ROW_FIELDS.get(table_field, (link,))
		row_meta = frappe.get_meta(meta.get_field(table_field).options)
		for row in ghost_rows(ghost_doctype, table_field, fields):
			if row.get(link) and frappe.db.exists(LINKS[link], row[link]):
				settings.append(
					table_field,
					{f: typed(row_meta.get_field(f).fieldtype, row.get(f)) for f in row},
				)
	return True


def copy_v0(settings, ghost: dict) -> bool:
	"""Ghost 0.x: global switch, DocType list and users list."""
	if not any(f in ghost for f in OLD_FIELDS):
		return False

	doctypes, users = (
		[v for v in old_rows(doctype, field) if frappe.db.exists(link, v)]
		for doctype, field, link in OLD_TABLES
	)

	if cint(ghost.get("hide_document_viewers_globally")):
		settings.update({"enabled": 1, "hide_live_viewers": 1})
	elif doctypes:
		settings.update({"enabled": 1, "hide_live_viewers": 1})
		settings.doctype_scope = (
			"All DocTypes Except Selected"
			if cint(ghost.get("invert_doctype_list_selection"))
			else "Selected DocTypes"
		)
		settings.set("doctypes", [{"document_type": name} for name in doctypes])
		if users:
			print(
				"Presence: Ghost 0.x hid everyone on some DocTypes and some users everywhere. "
				"Only the DocType rule was carried over; review Presence Settings."
			)
	elif users:
		settings.update({"enabled": 1, "hide_live_viewers": 1})
		settings.user_scope = (
			"Everyone Except Selected Users"
			if cint(ghost.get("invert_users_list_selection"))
			else "Selected Users"
		)
		settings.set("users", [{"user": name} for name in users])
	else:
		return False
	return True


def typed(fieldtype: str, value):
	"""Ghost's values come back as stored text. Numbers and checks get their type;
	other values, such as times, stay as text, which every database accepts."""
	if value in (None, ""):
		return None
	if fieldtype in ("Check", "Int"):
		return cint(value)
	if fieldtype in ("Float", "Currency", "Percent"):
		return flt(value)
	return value


def ghost_rows(doctype: str, parentfield: str, fields: tuple[str, ...]) -> list[dict]:
	if not frappe.db.table_exists(doctype):
		return []
	fields = [f for f in fields if frappe.db.has_column(doctype, f)]
	table = frappe.qb.DocType(doctype)
	return (
		frappe.qb.from_(table)
		.select(*(table[f] for f in fields))
		.where((table.parent == GHOST_SETTINGS) & (table.parentfield == parentfield))
		.orderby(table.idx)
		.run(as_dict=True)
	)


def old_rows(doctype: str, field: str) -> list[str]:
	if not frappe.db.table_exists(doctype):
		return []
	table = frappe.qb.DocType(doctype)
	rows = (
		frappe.qb.from_(table)
		.select(table[field])
		.where(table.parent == GHOST_SETTINGS)
		.orderby(table.idx)
		.run(pluck=True)
	)
	return [r for r in rows if r]
