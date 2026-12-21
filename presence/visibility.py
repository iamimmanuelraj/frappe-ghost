# Copyright (c) 2026, Immanuel Raj and contributors
# For license information, please see license.txt

"""The rules that decide whether a user is hidden.

Everything that hides a user (the live viewer list on both realtime servers and
the View Log hook) asks this module, so a setting behaves the same whichever
route a client uses: Desk, the REST/RPC API, the JS or React SDKs, or a raw
socket.

A user is hidden for a feature when all of these hold:

1. Presence is enabled and that feature is switched on.
2. The user is in scope ("Everyone", "Selected Users" or "Everyone Except
   Selected Users").
3. The DocType is in scope ("All DocTypes", "Selected DocTypes" or "All
   DocTypes Except Selected").
4. The moment falls inside the schedule: the user's own time window when the
   row has Own Time Window ticked, otherwise the global schedule ("Always", "Daily Time Window"
   or "Date and Time Range").

A viewer always sees themselves, and a viewer holding one of the "Roles That
Can See Hidden Users" sees everyone.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, time, timedelta

import frappe
from frappe.utils import get_datetime, get_time, now_datetime

SETTINGS = "Presence Settings"

FEATURE_LIVE_VIEWERS = "live_viewers"
FEATURE_VIEW_HISTORY = "view_history"
FEATURES = {
	FEATURE_LIVE_VIEWERS: "hide_live_viewers",
	FEATURE_VIEW_HISTORY: "hide_view_history",
}

USERS_EVERYONE = "Everyone"
USERS_SELECTED = "Selected Users"
USERS_EXCEPT = "Everyone Except Selected Users"

DOCTYPES_ALL = "All DocTypes"
DOCTYPES_SELECTED = "Selected DocTypes"
DOCTYPES_EXCEPT = "All DocTypes Except Selected"

SCHEDULE_ALWAYS = "Always"
SCHEDULE_DAILY = "Daily Time Window"
SCHEDULE_RANGE = "Date and Time Range"

WEEKDAY_FIELDS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

# Never hidden: these are not people.
ALWAYS_VISIBLE = frozenset(("Guest",))


def get_settings():
	return frappe.get_cached_doc(SETTINGS)


def is_hidden(
	user: str,
	feature: str,
	doctype: str | None = None,
	at: datetime | str | None = None,
	settings=None,
) -> bool:
	"""Whether ``user`` is hidden for ``feature`` on ``doctype`` at the moment ``at``.

	``at`` defaults to now, in the system time zone."""
	if feature not in FEATURES:
		raise ValueError(f"Unknown Presence feature: {feature}")
	if not user or user in ALWAYS_VISIBLE:
		return False

	settings = settings or get_settings()
	if not settings.enabled or not settings.get(FEATURES[feature]):
		return False
	if not _doctype_in_scope(settings, doctype):
		return False

	in_scope, row = _user_in_scope(settings, user)
	if not in_scope:
		return False

	moment = get_datetime(at) if at else now_datetime()
	if row is not None and row.get("own_window"):
		return _in_daily_window(moment, row.from_time, row.to_time, _weekdays(settings))
	return _in_schedule(settings, moment)


def can_see_hidden(viewer: str, settings=None) -> bool:
	"""Whether ``viewer`` holds a role that sees hidden users anyway."""
	settings = settings or get_settings()
	exempt = {row.role for row in settings.exempt_roles if row.role}
	if not exempt or not viewer or viewer in ALWAYS_VISIBLE:
		return False
	return bool(exempt.intersection(frappe.get_roles(viewer)))


def visible_viewers(
	doctype: str | None,
	viewers: Iterable[str],
	recipients: Iterable[str],
	at: datetime | str | None = None,
	settings=None,
) -> dict[str, list[str]]:
	"""For each recipient, the viewers of a document that recipient may see.

	Order is kept and duplicates are dropped. Each recipient always sees
	themselves when they are a viewer."""
	settings = settings or get_settings()
	moment = get_datetime(at) if at else now_datetime()
	viewers = list(dict.fromkeys(v for v in viewers if v))
	hidden = {v for v in viewers if is_hidden(v, FEATURE_LIVE_VIEWERS, doctype, moment, settings)}

	result = {}
	for recipient in dict.fromkeys(r for r in recipients if r):
		if not hidden or can_see_hidden(recipient, settings):
			result[recipient] = list(viewers)
		else:
			result[recipient] = [v for v in viewers if v == recipient or v not in hidden]
	return result


def _doctype_in_scope(settings, doctype: str | None) -> bool:
	scope = settings.doctype_scope or DOCTYPES_ALL
	if scope == DOCTYPES_ALL:
		return True
	listed = {row.document_type for row in settings.doctypes if row.document_type}
	if scope == DOCTYPES_SELECTED:
		return doctype in listed
	if scope == DOCTYPES_EXCEPT:
		return doctype not in listed
	return False


def _user_in_scope(settings, user: str):
	"""(in scope, the user's row or None)."""
	scope = settings.user_scope or USERS_EVERYONE
	if scope == USERS_EVERYONE:
		return True, None
	row = next((r for r in settings.users if r.user == user), None)
	if scope == USERS_SELECTED:
		return row is not None, row
	if scope == USERS_EXCEPT:
		return row is None, None
	return False, None


def _weekdays(settings) -> set[int]:
	return {i for i, field in enumerate(WEEKDAY_FIELDS) if settings.get(field)}


def _in_schedule(settings, moment: datetime) -> bool:
	schedule = settings.schedule or SCHEDULE_ALWAYS
	if schedule == SCHEDULE_ALWAYS:
		return True
	if schedule == SCHEDULE_DAILY:
		return _in_daily_window(moment, settings.from_time, settings.to_time, _weekdays(settings))
	if schedule == SCHEDULE_RANGE:
		start = get_datetime(settings.from_datetime) if settings.from_datetime else None
		end = get_datetime(settings.to_datetime) if settings.to_datetime else None
		if start and moment < start:
			return False
		if end and moment >= end:
			return False
		return True
	return False


def _in_daily_window(moment: datetime, start, end, weekdays: set[int]) -> bool:
	"""Inside [start, end) on an active weekday.

	A window whose end is before its start runs past midnight and belongs to the
	day it starts on (22:00 to 06:00 on Monday covers Monday night to Tuesday
	morning). A missing start means midnight, a missing end means the end of the
	day, and equal times mean the whole day."""
	start = _to_time(start) or time(0, 0)
	end = _to_time(end)
	clock = moment.time()
	today = moment.weekday()
	yesterday = (moment.date() - timedelta(days=1)).weekday()

	if end is None:
		return today in weekdays and clock >= start
	if start == end:
		return today in weekdays
	if start < end:
		return today in weekdays and start <= clock < end
	# Past midnight.
	return (today in weekdays and clock >= start) or (yesterday in weekdays and clock < end)


def _to_time(value) -> time | None:
	if value in (None, ""):
		return None
	if isinstance(value, time):
		return value
	if isinstance(value, timedelta):
		return (datetime.combine(date.min, time(0)) + value).time()
	return get_time(value)
