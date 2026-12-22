# Copyright (c) 2026, Immanuel Raj and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase as IntegrationTestCase

from presence import visibility as v
from presence.tests.utils import make_role, make_user, set_settings

USER = "presence-settings@example.com"


class TestPresenceSettings(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_role("Presence Test Role")
		make_user(USER)

	def assertRejected(self, **values):
		with self.assertRaises(frappe.ValidationError):
			set_settings(**values)

	def test_defaults_hide_nothing(self):
		set_settings()
		settings = frappe.get_cached_doc("Presence Settings")
		self.assertFalse(v.is_hidden(USER, v.FEATURE_LIVE_VIEWERS, "Note", settings=settings))

	def test_selected_users_needs_a_user(self):
		self.assertRejected(enabled=1, user_scope=v.USERS_SELECTED)
		self.assertRejected(enabled=1, user_scope=v.USERS_EXCEPT)

	def test_duplicate_rows_are_rejected(self):
		self.assertRejected(user_scope=v.USERS_SELECTED, users=[{"user": USER}, {"user": USER}])
		self.assertRejected(
			doctype_scope=v.DOCTYPES_SELECTED,
			doctypes=[{"document_type": "Note"}, {"document_type": "Note"}],
		)
		self.assertRejected(exempt_roles=[{"role": "System Manager"}, {"role": "System Manager"}])

	def test_selected_doctypes_needs_a_doctype(self):
		self.assertRejected(doctype_scope=v.DOCTYPES_SELECTED)
		self.assertRejected(doctype_scope=v.DOCTYPES_EXCEPT)

	def test_row_windows_only_with_selected_users(self):
		row = {"user": USER, "own_window": 1, "from_time": "09:00:00", "to_time": "10:00:00"}
		self.assertRejected(user_scope=v.USERS_EXCEPT, users=[row])
		set_settings(user_scope=v.USERS_SELECTED, users=[row])

	def test_row_window_needs_both_times(self):
		# Checked on the controller directly: on save Frappe v15 fills an empty Time field
		# in a new row with the current time, so the gap can only come from an import.
		doc = frappe.get_doc("Presence Settings")
		doc.user_scope = v.USERS_SELECTED
		doc.set("users", [])
		doc.append("users", {"user": USER, "own_window": 1, "from_time": "09:00:00"})
		doc.users[0].to_time = None
		with self.assertRaises(frappe.ValidationError):
			doc.run_method("validate")

	def test_row_times_are_ignored_without_own_window(self):
		"""New rows get the current time filled in; that must not hide anyone by itself."""
		set_settings(
			enabled=1,
			hide_live_viewers=1,
			user_scope=v.USERS_SELECTED,
			users=[{"user": USER, "own_window": 0, "from_time": "00:00:00", "to_time": "00:00:01"}],
		)
		self.assertTrue(v.is_hidden(USER, v.FEATURE_LIVE_VIEWERS, "Note", at="2026-01-14 12:00:00"))

	def test_daily_window_needs_times_and_a_day(self):
		self.assertRejected(schedule=v.SCHEDULE_DAILY, from_time="09:00:00")
		self.assertRejected(
			schedule=v.SCHEDULE_DAILY,
			from_time="09:00:00",
			to_time="17:00:00",
			**dict.fromkeys(v.WEEKDAY_FIELDS, 0),
		)
		set_settings(schedule=v.SCHEDULE_DAILY, from_time="09:00:00", to_time="17:00:00")

	def test_range_needs_an_end_after_its_start(self):
		self.assertRejected(schedule=v.SCHEDULE_RANGE)
		self.assertRejected(
			schedule=v.SCHEDULE_RANGE, from_datetime="2026-02-01 00:00:00", to_datetime="2026-01-01 00:00:00"
		)
		set_settings(schedule=v.SCHEDULE_RANGE, from_datetime="2026-01-01 00:00:00")

	def test_only_system_manager_can_change_settings(self):
		frappe.set_user(USER)
		try:
			self.assertFalse(frappe.has_permission("Presence Settings", "write"))
			self.assertFalse(frappe.has_permission("Presence Settings", "read"))
		finally:
			frappe.set_user("Administrator")

	def test_saved_settings_reach_the_rules_at_once(self):
		set_settings(enabled=1, hide_live_viewers=1, user_scope=v.USERS_SELECTED, users=[{"user": USER}])
		self.assertTrue(v.is_hidden(USER, v.FEATURE_LIVE_VIEWERS, "Note"))
		set_settings(enabled=0, hide_live_viewers=1, user_scope=v.USERS_SELECTED, users=[{"user": USER}])
		self.assertFalse(v.is_hidden(USER, v.FEATURE_LIVE_VIEWERS, "Note"))
