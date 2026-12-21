# Copyright (c) 2026, Immanuel Raj and contributors
# For license information, please see license.txt

"""Installing Presence copies settings from the Ghost app it replaces.

Ghost's tables are made here by hand, in the two layouts Ghost has used, so the
tests don't need Ghost installed."""

from datetime import time

import frappe
from frappe.tests.utils import FrappeTestCase as IntegrationTestCase
from frappe.utils import get_time

from presence.install import import_from_ghost
from presence.tests.utils import ROLE, TRACKED_DOCTYPE, make_doctype, make_role, make_user, set_settings

USER = "presence-import@example.com"
OTHER = "presence-import-other@example.com"
MISSING = "presence-import-missing@example.com"

CURRENT_TABLES = {
	"Ghost User": ("user", "own_window", "from_time", "to_time"),
	"Ghost DocType": ("document_type",),
	"Ghost Role": ("role",),
}
V0_TABLES = {"DocType List": ("doctype_list",), "User List": ("users_list",)}


def make_table(doctype: str, fields: tuple[str, ...]) -> None:
	columns = ", ".join(f"`{f}` varchar(140)" for f in ("name", "parent", "parentfield", *fields))
	frappe.db.sql_ddl(f"create table `tab{doctype}` ({columns}, `idx` int)")


def add_rows(doctype: str, parentfield: str, rows: list[dict]) -> None:
	for idx, row in enumerate(rows, 1):
		frappe.db.sql(
			f"insert into `tab{doctype}` (`name`, `parent`, `parentfield`, `idx`, {', '.join(f'`{k}`' for k in row)})"
			f" values (%s, %s, %s, %s, {', '.join(['%s'] * len(row))})",
			(frappe.generate_hash(length=10), "Ghost Settings", parentfield, idx, *row.values()),
		)


def set_ghost_singles(values: dict) -> None:
	for field, value in values.items():
		frappe.db.sql(
			"insert into `tabSingles` (`doctype`, `field`, `value`) values (%s, %s, %s)",
			("Ghost Settings", field, value),
		)


class TestImportFromGhost(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_role(ROLE)
		make_user(USER)
		make_user(OTHER)
		make_doctype(TRACKED_DOCTYPE)

	def setUp(self):
		self.drop_ghost()
		set_settings()

	def tearDown(self):
		self.drop_ghost()
		set_settings()
		frappe.db.commit()

	def drop_ghost(self):
		frappe.db.delete("Singles", {"doctype": "Ghost Settings"})
		for doctype in (*CURRENT_TABLES, *V0_TABLES):
			if frappe.db.table_exists(doctype):
				frappe.db.sql_ddl(f"drop table `tab{doctype}`")
		frappe.db.commit()

	def settings(self):
		return frappe.get_doc("Presence Settings")

	def test_nothing_to_import(self):
		self.assertFalse(import_from_ghost())
		self.assertFalse(self.settings().enabled)

	def test_current_layout_is_copied_as_it_is(self):
		set_ghost_singles(
			{
				"enabled": "1",
				"hide_live_viewers": "1",
				"hide_view_history": "1",
				"user_scope": "Selected Users",
				"doctype_scope": "Selected DocTypes",
				"schedule": "Daily Time Window",
				"from_time": "09:00:00",
				"to_time": "18:00:00",
				"monday": "1",
				"tuesday": "1",
				"wednesday": "0",
				"thursday": "1",
				"friday": "1",
				"saturday": "0",
				"sunday": "0",
			}
		)
		for doctype, fields in CURRENT_TABLES.items():
			make_table(doctype, fields)
		add_rows(
			"Ghost User",
			"users",
			[
				{"user": USER, "own_window": "1", "from_time": "13:00:00", "to_time": "14:00:00"},
				{"user": MISSING, "own_window": "0"},
				{"user": OTHER, "own_window": "0"},
			],
		)
		add_rows(
			"Ghost DocType",
			"doctypes",
			[{"document_type": TRACKED_DOCTYPE}, {"document_type": "No Such DocType"}],
		)
		add_rows("Ghost Role", "exempt_roles", [{"role": ROLE}])

		self.assertTrue(import_from_ghost())
		s = self.settings()
		self.assertEqual((s.enabled, s.hide_live_viewers, s.hide_view_history), (1, 1, 1))
		self.assertEqual(
			(s.user_scope, s.doctype_scope, s.schedule),
			("Selected Users", "Selected DocTypes", "Daily Time Window"),
		)
		self.assertEqual((get_time(s.from_time), get_time(s.to_time)), (time(9), time(18)))
		self.assertEqual(
			[s.monday, s.tuesday, s.wednesday, s.thursday, s.friday, s.saturday, s.sunday],
			[1, 1, 0, 1, 1, 0, 0],
		)
		self.assertEqual([r.user for r in s.users], [USER, OTHER])
		self.assertEqual(s.users[0].own_window, 1)
		self.assertEqual((get_time(s.users[0].from_time), get_time(s.users[0].to_time)), (time(13), time(14)))
		self.assertEqual([r.document_type for r in s.doctypes], [TRACKED_DOCTYPE])
		self.assertEqual([r.role for r in s.exempt_roles], [ROLE])

	def test_v0_global_switch(self):
		set_ghost_singles({"hide_document_viewers_globally": "1"})
		self.assertTrue(import_from_ghost())
		s = self.settings()
		self.assertEqual((s.enabled, s.hide_live_viewers, s.hide_view_history), (1, 1, 0))
		self.assertEqual((s.user_scope, s.doctype_scope), ("Everyone", "All DocTypes"))

	def test_v0_inverted_users_list(self):
		set_ghost_singles({"hide_document_viewers_globally": "0", "invert_users_list_selection": "1"})
		make_table("User List", V0_TABLES["User List"])
		add_rows("User List", "users_list", [{"users_list": USER}, {"users_list": MISSING}])
		self.assertTrue(import_from_ghost())
		s = self.settings()
		self.assertEqual((s.enabled, s.hide_live_viewers), (1, 1))
		self.assertEqual(s.user_scope, "Everyone Except Selected Users")
		self.assertEqual([r.user for r in s.users], [USER])

	def test_v0_doctypes_and_users_keeps_only_the_doctype_rule(self):
		set_ghost_singles({"hide_document_viewers_globally": "0", "invert_doctype_list_selection": "0"})
		for doctype, fields in V0_TABLES.items():
			make_table(doctype, fields)
		add_rows("DocType List", "doctype_list", [{"doctype_list": TRACKED_DOCTYPE}])
		add_rows("User List", "users_list", [{"users_list": USER}])
		self.assertTrue(import_from_ghost())
		s = self.settings()
		self.assertEqual(s.doctype_scope, "Selected DocTypes")
		self.assertEqual([r.document_type for r in s.doctypes], [TRACKED_DOCTYPE])
		self.assertEqual((s.user_scope, s.users), ("Everyone", []))

	def test_v0_with_nothing_switched_on(self):
		set_ghost_singles({"hide_document_viewers_globally": "0"})
		self.assertFalse(import_from_ghost())
		self.assertFalse(self.settings().enabled)

	def test_existing_settings_are_kept_unless_forced(self):
		set_settings(enabled=1, hide_view_history=1)
		set_ghost_singles({"hide_document_viewers_globally": "1"})
		self.assertFalse(import_from_ghost())
		self.assertEqual(self.settings().hide_live_viewers, 0)
		self.assertTrue(import_from_ghost(force=True))
		self.assertEqual(self.settings().hide_live_viewers, 1)
