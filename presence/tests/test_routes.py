# Copyright (c) 2026, Immanuel Raj and contributors
# For license information, please see license.txt

"""Hiding holds on every route a client can use.

- View history: the form load that Desk and the SDKs call (getdoc), Frappe's
  deferred insert, the REST resource API, the RPC list method and get_count.
- Live viewers: the endpoint Presence's realtime server asks, per recipient,
  with exempt roles, and its shared-secret guard.

Presence's v15 realtime server is exercised end to end by
presence/tests/realtime_e2e.js against a running bench (see the README)."""

from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.desk.form.load import getdoc
from frappe.tests.test_api import FrappeAPITestCase
from frappe.tests.utils import FrappeTestCase as IntegrationTestCase
from frappe.utils import add_to_date, now_datetime

from presence import visibility as v
from presence.tests.utils import (
	AUDITOR_ROLE,
	ROLE,
	TRACKED_DOCTYPE,
	make_doctype,
	make_role,
	make_user,
	set_settings,
)

HIDDEN = "presence-hidden@example.com"
VISIBLE = "presence-visible@example.com"
AUDITOR = "presence-auditor@example.com"


def setup_fixtures():
	make_role(ROLE)
	make_role(AUDITOR_ROLE)
	make_user(HIDDEN)
	make_user(VISIBLE)
	make_user(AUDITOR, roles=(ROLE, AUDITOR_ROLE))
	make_doctype(TRACKED_DOCTYPE)


def view_logs(doc) -> list[str]:
	return frappe.get_all(
		"View Log",
		filters={"reference_doctype": doc.doctype, "reference_name": doc.name},
		pluck="viewed_by",
	)


class TestViewHistory(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup_fixtures()

	def setUp(self):
		frappe.set_user("Administrator")
		self.doc = frappe.get_doc({"doctype": TRACKED_DOCTYPE, "title": "Pricing"}).insert()

	def tearDown(self):
		frappe.set_user("Administrator")

	def open_as(self, user):
		frappe.set_user(user)
		getdoc(self.doc.doctype, self.doc.name)
		docinfo = frappe.response.get("docinfo") or {}
		frappe.set_user("Administrator")
		return [row.owner for row in docinfo.get("views", [])]

	def test_feature_off_keeps_views(self):
		set_settings(enabled=1, hide_live_viewers=1)
		self.open_as(HIDDEN)
		self.assertIn(HIDDEN, view_logs(self.doc))

	def test_master_switch_off_keeps_views(self):
		set_settings(enabled=0, hide_view_history=1)
		self.open_as(HIDDEN)
		self.assertIn(HIDDEN, view_logs(self.doc))

	def test_selected_user_view_is_not_kept(self):
		set_settings(enabled=1, hide_view_history=1, user_scope=v.USERS_SELECTED, users=[{"user": HIDDEN}])
		self.open_as(HIDDEN)
		self.open_as(VISIBLE)
		self.assertEqual(view_logs(self.doc), [VISIBLE])
		# Desk's form sidebar reads the same docinfo the SDKs get.
		self.assertNotIn(HIDDEN, self.open_as(VISIBLE))
		self.assertFalse(frappe.db.exists("Deleted Document", {"deleted_doctype": "View Log"}))

	def test_except_mode_keeps_only_listed_users(self):
		set_settings(enabled=1, hide_view_history=1, user_scope=v.USERS_EXCEPT, users=[{"user": VISIBLE}])
		self.open_as(HIDDEN)
		self.open_as(VISIBLE)
		self.assertEqual(view_logs(self.doc), [VISIBLE])

	def test_doctype_scope(self):
		set_settings(
			enabled=1,
			hide_view_history=1,
			doctype_scope=v.DOCTYPES_EXCEPT,
			doctypes=[{"document_type": TRACKED_DOCTYPE}],
		)
		self.open_as(HIDDEN)
		self.assertIn(HIDDEN, view_logs(self.doc))

		set_settings(
			enabled=1,
			hide_view_history=1,
			doctype_scope=v.DOCTYPES_SELECTED,
			doctypes=[{"document_type": TRACKED_DOCTYPE}],
		)
		frappe.db.delete("View Log", {"reference_name": self.doc.name})
		self.open_as(HIDDEN)
		self.assertNotIn(HIDDEN, view_logs(self.doc))

	def test_schedule_is_judged_at_the_moment_of_the_view(self):
		now = now_datetime()
		set_settings(
			enabled=1,
			hide_view_history=1,
			schedule=v.SCHEDULE_RANGE,
			from_datetime=add_to_date(now, hours=1),
			to_datetime=add_to_date(now, hours=2),
		)
		self.open_as(HIDDEN)
		self.assertIn(HIDDEN, view_logs(self.doc))

		frappe.db.delete("View Log", {"reference_name": self.doc.name})
		later = add_to_date(now, minutes=90)
		with patch("frappe.model.document.now", return_value=str(later)):
			self.open_as(HIDDEN)
		self.assertNotIn(HIDDEN, view_logs(self.doc))

	def test_deferred_insert_route(self):
		"""Frappe defers View Log inserts on read replicas and flushes them later."""
		from frappe.deferred_insert import insert_record

		set_settings(enabled=1, hide_view_history=1, user_scope=v.USERS_SELECTED, users=[{"user": HIDDEN}])
		for user in (HIDDEN, VISIBLE):
			insert_record(
				{
					"doctype": "View Log",
					"viewed_by": user,
					"reference_doctype": self.doc.doctype,
					"reference_name": self.doc.name,
				},
				"View Log",
			)
		self.assertEqual(view_logs(self.doc), [VISIBLE])

	def test_no_list_update_names_the_hidden_viewer(self):
		set_settings(enabled=1, hide_view_history=1, user_scope=v.USERS_SELECTED, users=[{"user": HIDDEN}])
		with patch("frappe.model.document.frappe.publish_realtime") as publish:
			self.open_as(HIDDEN)
		for call in publish.call_args_list:
			message = call.kwargs.get("message") or (call.args[1] if len(call.args) > 1 else {})
			self.assertNotEqual((message or {}).get("doctype"), "View Log", call)


class TestViewHistoryOverHTTP(FrappeAPITestCase):
	"""The REST and RPC routes the JS and React SDKs use.

	The test client answers on its own database connection, so this test
	commits its data and removes it afterwards."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup_fixtures()
		frappe.db.commit()  # nosemgrep: the test client reads through its own connection

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.delete("View Log", {"reference_doctype": TRACKED_DOCTYPE})
		frappe.db.delete(TRACKED_DOCTYPE)
		set_settings()
		frappe.db.commit()  # nosemgrep
		super().tearDown()

	def test_rest_and_rpc_never_return_hidden_views(self):
		frappe.set_user("Administrator")
		doc = frappe.get_doc({"doctype": TRACKED_DOCTYPE, "title": "Roadmap"}).insert()
		set_settings(enabled=1, hide_view_history=1, user_scope=v.USERS_SELECTED, users=[{"user": HIDDEN}])
		for user in (HIDDEN, VISIBLE):
			frappe.set_user(user)
			getdoc(doc.doctype, doc.name)
		frappe.set_user("Administrator")
		sid = self.sid  # signs in on this connection, so commit before the client asks
		frappe.db.commit()  # nosemgrep

		filters = frappe.as_json([["reference_name", "=", doc.name]])

		res = self.get(self.resource("View Log"), {"sid": sid, "filters": filters, "fields": '["viewed_by"]'})
		self.assertEqual(res.status_code, 200)
		self.assertEqual([r["viewed_by"] for r in res.json["data"]], [VISIBLE])

		res = self.get(
			self.method("frappe.client.get_list"),
			{"sid": sid, "doctype": "View Log", "filters": filters, "fields": '["viewed_by"]'},
		)
		self.assertEqual([r["viewed_by"] for r in res.json["message"]], [VISIBLE])

		# Signed in by cookie: Frappe v15's get_count passes unknown arguments on.
		res = self.get(
			self.method("frappe.client.get_count"),
			{"doctype": "View Log", "filters": filters},
			headers={"Cookie": f"sid={sid}"},
		)
		self.assertEqual(res.json.get("message"), 1, res.json)

		res = self.get(
			self.method("frappe.desk.form.load.getdoc"),
			{"sid": sid, "doctype": doc.doctype, "name": doc.name},
		)
		self.assertEqual(res.status_code, 200)
		self.assertNotIn(HIDDEN, [row["owner"] for row in res.json["docinfo"]["views"]])


class TestLiveViewerLists(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup_fixtures()

	def lists(self, doctype=TRACKED_DOCTYPE):
		return v.visible_viewers(doctype, [HIDDEN, VISIBLE, AUDITOR], [HIDDEN, VISIBLE, AUDITOR])

	def test_off_everyone_sees_everyone(self):
		set_settings(enabled=1, hide_view_history=1)
		for seen in self.lists().values():
			self.assertEqual(seen, [HIDDEN, VISIBLE, AUDITOR])

	def test_hidden_user_is_seen_only_by_themselves_and_exempt_roles(self):
		set_settings(
			enabled=1,
			hide_live_viewers=1,
			user_scope=v.USERS_SELECTED,
			users=[{"user": HIDDEN}],
			exempt_roles=[{"role": AUDITOR_ROLE}],
		)
		lists = self.lists()
		self.assertEqual(lists[VISIBLE], [VISIBLE, AUDITOR])
		self.assertEqual(lists[HIDDEN], [HIDDEN, VISIBLE, AUDITOR])
		self.assertEqual(lists[AUDITOR], [HIDDEN, VISIBLE, AUDITOR])

	def test_everyone_hidden(self):
		set_settings(enabled=1, hide_live_viewers=1)
		lists = self.lists()
		self.assertEqual(lists[VISIBLE], [VISIBLE])
		self.assertEqual(lists[HIDDEN], [HIDDEN])
		self.assertEqual(lists[AUDITOR], [AUDITOR])

	def test_doctype_outside_scope(self):
		set_settings(
			enabled=1,
			hide_live_viewers=1,
			doctype_scope=v.DOCTYPES_SELECTED,
			doctypes=[{"document_type": "ToDo"}],
		)
		self.assertEqual(self.lists()[VISIBLE], [HIDDEN, VISIBLE, AUDITOR])
		self.assertEqual(self.lists("ToDo")[VISIBLE], [VISIBLE])

	def test_daily_window_from_saved_settings(self):
		"""Saved Time fields round-trip through the database and the cache."""
		now = now_datetime()
		start = (now - timedelta(minutes=5)).strftime("%H:%M:%S")
		end = (now + timedelta(minutes=5)).strftime("%H:%M:%S")
		set_settings(enabled=1, hide_live_viewers=1, schedule=v.SCHEDULE_DAILY, from_time=start, to_time=end)
		self.assertEqual(self.lists()[VISIBLE], [VISIBLE])
		set_settings(
			enabled=1,
			hide_live_viewers=1,
			schedule=v.SCHEDULE_DAILY,
			from_time=(now + timedelta(hours=1)).strftime("%H:%M:%S"),
			to_time=(now + timedelta(hours=2)).strftime("%H:%M:%S"),
		)
		if (now + timedelta(hours=2)).date() == now.date():
			self.assertEqual(self.lists()[VISIBLE], [HIDDEN, VISIBLE, AUDITOR])


def get_realtime_secret() -> str:
	"""The secret Presence's realtime server shares with the web server, made here if needed."""
	from frappe.utils.background_jobs import get_redis_connection_without_auth

	from presence.api.realtime import SECRET_KEY

	redis = get_redis_connection_without_auth()
	redis.set(SECRET_KEY, frappe.generate_hash(length=32), nx=True)
	return redis.get(SECRET_KEY).decode()


class TestRealtimeEndpoint(FrappeAPITestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup_fixtures()

	def call(self, method, secret, signed_in=True):
		headers = {"X-Presence-Realtime-Secret": secret} if secret else {}
		params = {"doctype": TRACKED_DOCTYPE, "users": frappe.as_json([HIDDEN, VISIBLE])}
		if signed_in:
			params["sid"] = self.sid
			frappe.db.commit()  # nosemgrep: signing in writes on this connection
		return self.get(self.method(f"presence.api.realtime.{method}"), params, headers=headers)

	def test_needs_the_shared_secret(self):
		for method in ("viewer_lists", "session"):
			self.assertEqual(self.call(method, None).status_code, 403)
			self.assertEqual(self.call(method, "wrong-secret").status_code, 403)

	def test_needs_a_signed_in_viewer(self):
		for method in ("viewer_lists", "session"):
			self.assertEqual(self.call(method, get_realtime_secret(), signed_in=False).status_code, 403)

	def test_session_says_presence_is_installed(self):
		res = self.call("session", get_realtime_secret())
		self.assertEqual(res.status_code, 200)
		self.assertEqual(res.json["message"], {"installed": True})

	def test_returns_lists_with_the_secret(self):
		set_settings(enabled=1, hide_live_viewers=1, user_scope=v.USERS_SELECTED, users=[{"user": HIDDEN}])
		frappe.db.commit()  # nosemgrep: the test client reads through its own connection
		try:
			res = self.call("viewer_lists", get_realtime_secret())
			self.assertEqual(res.status_code, 200)
			self.assertEqual(res.json["message"], {HIDDEN: [HIDDEN, VISIBLE], VISIBLE: [VISIBLE]})
		finally:
			set_settings()
			frappe.db.commit()  # nosemgrep


class TestMyStatus(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		setup_fixtures()

	def test_status_for_current_user(self):
		from presence.api import get_my_status

		set_settings(enabled=1, hide_live_viewers=1, user_scope=v.USERS_SELECTED, users=[{"user": HIDDEN}])
		frappe.set_user(HIDDEN)
		self.assertEqual(get_my_status(), {v.FEATURE_LIVE_VIEWERS: True, v.FEATURE_VIEW_HISTORY: False})
		frappe.set_user(VISIBLE)
		self.assertEqual(get_my_status(), {v.FEATURE_LIVE_VIEWERS: False, v.FEATURE_VIEW_HISTORY: False})
		frappe.set_user("Administrator")
