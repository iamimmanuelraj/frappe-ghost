# Copyright (c) 2026, Immanuel Raj and contributors
# For license information, please see license.txt

"""Every Presence setting alone and in every combination, against a hand-written truth table.

The expected results below are written out by hand (when a moment is inside a
window, which user and DocType are in scope), not computed with presence's own
helpers, so the rules are checked against an independent answer."""

from datetime import datetime
from itertools import product

import frappe
from frappe.tests.utils import FrappeTestCase as IntegrationTestCase

from presence import visibility as v

HIDDEN = "presence-listed@example.com"
OTHER = "presence-other@example.com"
LISTED_DOCTYPE = "Note"
OTHER_DOCTYPE = "ToDo"

# Wednesday 14 Jan 2026 and friends.
MOMENTS = {
	"wed_1030": datetime(2026, 1, 14, 10, 30),
	"wed_1330": datetime(2026, 1, 14, 13, 30),
	"wed_1800": datetime(2026, 1, 14, 18, 0),
	"sat_1030": datetime(2026, 1, 17, 10, 30),
	"mar_wed_1030": datetime(2026, 3, 4, 10, 30),
}

# Global schedule: is each moment inside it?
SCHEDULES = {
	v.SCHEDULE_ALWAYS: ({}, dict.fromkeys(MOMENTS, True)),
	# 09:00 to 17:00, Monday to Friday.
	v.SCHEDULE_DAILY: (
		{"from_time": "09:00:00", "to_time": "17:00:00"},
		{"wed_1030": True, "wed_1330": True, "wed_1800": False, "sat_1030": False, "mar_wed_1030": True},
	),
	# 1 Jan 2026 to 1 Feb 2026.
	v.SCHEDULE_RANGE: (
		{"from_datetime": "2026-01-01 00:00:00", "to_datetime": "2026-02-01 00:00:00"},
		{"wed_1030": True, "wed_1330": True, "wed_1800": True, "sat_1030": True, "mar_wed_1030": False},
	),
}

# A per-user window of 13:00 to 14:00 on the listed user's row, Monday to Friday.
ROW_WINDOW = {
	"wed_1030": False,
	"wed_1330": True,
	"wed_1800": False,
	"sat_1030": False,
	"mar_wed_1030": False,
}

WEEKDAYS = {"monday": 1, "tuesday": 1, "wednesday": 1, "thursday": 1, "friday": 1, "saturday": 0, "sunday": 0}


def make_settings(
	enabled=1,
	live=1,
	history=1,
	user_scope=v.USERS_EVERYONE,
	doctype_scope=v.DOCTYPES_ALL,
	schedule=v.SCHEDULE_ALWAYS,
	row_window=False,
	exempt_roles=(),
	**extra,
):
	# A row without Own Time Window still carries times, as Frappe fills Time fields in.
	row = frappe._dict(user=HIDDEN, own_window=0, from_time="08:00:00", to_time="08:00:01")
	if row_window:
		row.update(own_window=1, from_time="13:00:00", to_time="14:00:00")
	settings = frappe._dict(
		enabled=enabled,
		hide_live_viewers=live,
		hide_view_history=history,
		user_scope=user_scope,
		users=[row] if user_scope != v.USERS_EVERYONE else [],
		doctype_scope=doctype_scope,
		doctypes=[frappe._dict(document_type=LISTED_DOCTYPE)] if doctype_scope != v.DOCTYPES_ALL else [],
		schedule=schedule,
		exempt_roles=[frappe._dict(role=r) for r in exempt_roles],
		**WEEKDAYS,
	)
	settings.update(SCHEDULES[schedule][0])
	settings.update(extra)
	return settings


def expected_hidden(case, feature, user, doctype, moment):
	enabled, live, history, user_scope, doctype_scope, schedule, row_window = case
	if not enabled:
		return False
	if not (live if feature == v.FEATURE_LIVE_VIEWERS else history):
		return False
	user_ok = {
		v.USERS_EVERYONE: True,
		v.USERS_SELECTED: user == HIDDEN,
		v.USERS_EXCEPT: user != HIDDEN,
	}[user_scope]
	doctype_ok = {
		v.DOCTYPES_ALL: True,
		v.DOCTYPES_SELECTED: doctype == LISTED_DOCTYPE,
		v.DOCTYPES_EXCEPT: doctype != LISTED_DOCTYPE,
	}[doctype_scope]
	if not (user_ok and doctype_ok):
		return False
	if row_window and user_scope == v.USERS_SELECTED and user == HIDDEN:
		return ROW_WINDOW[moment]
	return SCHEDULES[schedule][1][moment]


class TestEveryCombination(IntegrationTestCase):
	def test_is_hidden_every_combination(self):
		"""2 x 2 x 2 x 3 x 3 x 3 x 2 settings, for 2 features, 2 users, 2 DocTypes and 5 moments."""
		cases = list(
			product(
				(0, 1),  # enabled
				(0, 1),  # live viewers
				(0, 1),  # view history
				(v.USERS_EVERYONE, v.USERS_SELECTED, v.USERS_EXCEPT),
				(v.DOCTYPES_ALL, v.DOCTYPES_SELECTED, v.DOCTYPES_EXCEPT),
				tuple(SCHEDULES),
				(False, True),  # per-user window on the listed row
			)
		)
		failures, checked = [], 0
		for case in cases:
			enabled, live, history, user_scope, doctype_scope, schedule, row_window = case
			if row_window and user_scope != v.USERS_SELECTED:
				continue  # rejected by Presence Settings validation
			settings = make_settings(enabled, live, history, user_scope, doctype_scope, schedule, row_window)
			for feature, user, doctype, moment in product(
				v.FEATURES, (HIDDEN, OTHER), (LISTED_DOCTYPE, OTHER_DOCTYPE), MOMENTS
			):
				got = v.is_hidden(user, feature, doctype, MOMENTS[moment], settings)
				want = expected_hidden(case, feature, user, doctype, moment)
				checked += 1
				if got != want:
					failures.append((case, feature, user, doctype, moment, got, want))
		self.assertGreater(checked, 5000)
		self.assertEqual(failures, [], f"{len(failures)} of {checked} combinations wrong")

	def test_guest_and_empty_user_are_never_hidden(self):
		settings = make_settings()
		for user in ("Guest", "", None):
			self.assertFalse(v.is_hidden(user, v.FEATURE_LIVE_VIEWERS, "Note", settings=settings))

	def test_unknown_feature_raises(self):
		with self.assertRaises(ValueError):
			v.is_hidden(HIDDEN, "everything", settings=make_settings())

	def test_no_doctype_only_matches_all_doctypes(self):
		for scope, want in (
			(v.DOCTYPES_ALL, True),
			(v.DOCTYPES_SELECTED, False),
			(v.DOCTYPES_EXCEPT, True),
		):
			settings = make_settings(doctype_scope=scope)
			self.assertEqual(
				v.is_hidden(HIDDEN, v.FEATURE_LIVE_VIEWERS, None, settings=settings), want, scope
			)


class TestTimeWindows(IntegrationTestCase):
	def check(self, settings, table):
		for moment, want in table.items():
			got = v.is_hidden(HIDDEN, v.FEATURE_LIVE_VIEWERS, "Note", moment, settings)
			self.assertEqual(got, want, moment)

	def test_daily_window_start_is_inclusive_end_is_exclusive(self):
		settings = make_settings(schedule=v.SCHEDULE_DAILY)
		self.check(
			settings,
			{
				datetime(2026, 1, 14, 8, 59, 59): False,
				datetime(2026, 1, 14, 9, 0, 0): True,
				datetime(2026, 1, 14, 16, 59, 59): True,
				datetime(2026, 1, 14, 17, 0, 0): False,
			},
		)

	def test_overnight_window_belongs_to_the_day_it_starts(self):
		days = dict.fromkeys(WEEKDAYS, 0) | {"monday": 1}
		settings = make_settings(schedule=v.SCHEDULE_DAILY, from_time="22:00:00", to_time="06:00:00", **days)
		self.check(
			settings,
			{
				datetime(2026, 1, 12, 21, 59): False,  # Monday, before it starts
				datetime(2026, 1, 12, 22, 0): True,  # Monday night
				datetime(2026, 1, 13, 5, 59): True,  # Tuesday early morning
				datetime(2026, 1, 13, 6, 0): False,  # Tuesday, after it ends
				datetime(2026, 1, 13, 23, 0): False,  # Tuesday night: Tuesday is off
				datetime(2026, 1, 12, 5, 0): False,  # Monday morning: Sunday is off
				datetime(2026, 1, 18, 23, 0): False,  # Sunday night
			},
		)

	def test_equal_times_cover_the_whole_day(self):
		settings = make_settings(schedule=v.SCHEDULE_DAILY, from_time="00:00:00", to_time="00:00:00")
		self.check(
			settings,
			{
				datetime(2026, 1, 14, 0, 0): True,
				datetime(2026, 1, 14, 23, 59): True,
				datetime(2026, 1, 17, 12, 0): False,  # Saturday is off
			},
		)

	def test_range_with_open_ends(self):
		start_only = make_settings(schedule=v.SCHEDULE_RANGE, to_datetime=None)
		self.check(start_only, {datetime(2025, 12, 31, 23, 59): False, datetime(2030, 1, 1): True})
		end_only = make_settings(schedule=v.SCHEDULE_RANGE, from_datetime=None)
		self.check(end_only, {datetime(2000, 1, 1): True, datetime(2026, 2, 1, 0, 0): False})

	def test_row_window_overrides_global_schedule(self):
		settings = make_settings(
			user_scope=v.USERS_SELECTED, schedule=v.SCHEDULE_RANGE, row_window=True, to_datetime=None
		)
		# Inside the row window but before the range starts: the row window decides.
		self.check(settings, {datetime(2025, 6, 4, 13, 30): True, datetime(2026, 1, 14, 10, 0): False})

	def test_time_values_from_the_database(self):
		"""Time fields come back from MariaDB as timedelta."""
		from datetime import timedelta

		settings = make_settings(
			schedule=v.SCHEDULE_DAILY, from_time=timedelta(hours=9), to_time=timedelta(hours=17)
		)
		self.check(settings, {datetime(2026, 1, 14, 10, 0): True, datetime(2026, 1, 14, 18, 0): False})

	def test_defaults_to_now(self):
		settings = make_settings(schedule=v.SCHEDULE_RANGE, from_datetime="2000-01-01", to_datetime=None)
		self.assertTrue(v.is_hidden(HIDDEN, v.FEATURE_LIVE_VIEWERS, "Note", settings=settings))
