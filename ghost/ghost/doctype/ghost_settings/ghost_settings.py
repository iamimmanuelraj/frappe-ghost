# Copyright (c) 2026, Immanuel Raj and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_datetime

from ghost import visibility


class GhostSettings(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from ghost.ghost.doctype.ghost_doctype.ghost_doctype import GhostDocType
		from ghost.ghost.doctype.ghost_role.ghost_role import GhostRole
		from ghost.ghost.doctype.ghost_user.ghost_user import GhostUser

		doctype_scope: DF.Literal["All DocTypes", "Selected DocTypes", "All DocTypes Except Selected"]
		doctypes: DF.TableMultiSelect[GhostDocType]
		enabled: DF.Check
		exempt_roles: DF.TableMultiSelect[GhostRole]
		friday: DF.Check
		from_datetime: DF.Datetime | None
		from_time: DF.Time | None
		hide_live_viewers: DF.Check
		hide_view_history: DF.Check
		monday: DF.Check
		saturday: DF.Check
		schedule: DF.Literal["Always", "Daily Time Window", "Date and Time Range"]
		sunday: DF.Check
		thursday: DF.Check
		to_datetime: DF.Datetime | None
		to_time: DF.Time | None
		tuesday: DF.Check
		user_scope: DF.Literal["Everyone", "Selected Users", "Everyone Except Selected Users"]
		users: DF.Table[GhostUser]
		wednesday: DF.Check
	# end: auto-generated types

	def validate(self):
		self.user_scope = self.user_scope or visibility.USERS_EVERYONE
		self.doctype_scope = self.doctype_scope or visibility.DOCTYPES_ALL
		self.schedule = self.schedule or visibility.SCHEDULE_ALWAYS
		self.validate_users()
		self.validate_doctypes()
		self.validate_schedule()
		self.validate_unique("exempt_roles", "role", _("Role"))

	def on_update(self):
		if self.enabled and not (self.hide_live_viewers or self.hide_view_history):
			frappe.msgprint(
				_("Ghost is enabled but no feature is switched on, so nobody is hidden yet."),
				indicator="orange",
				alert=True,
			)

	def validate_users(self):
		self.validate_unique("users", "user", _("User"))
		if self.user_scope == visibility.USERS_EVERYONE:
			return
		if not self.users:
			frappe.throw(_("Add at least one user to the Users table."), title=_("Who to Hide"))
		for row in self.users:
			if not row.own_window:
				continue
			if self.user_scope != visibility.USERS_SELECTED:
				frappe.throw(
					_("Row {0}: Own Time Window only applies when hiding Selected Users.").format(row.idx),
					title=_("Who to Hide"),
				)
			if not (row.from_time and row.to_time):
				frappe.throw(
					_("Row {0}: set both From Time and To Time for its own time window.").format(row.idx),
					title=_("Who to Hide"),
				)
		if any(row.own_window for row in self.users):
			self.validate_weekdays()

	def validate_doctypes(self):
		self.validate_unique("doctypes", "document_type", _("DocType"))
		if self.doctype_scope != visibility.DOCTYPES_ALL and not self.doctypes:
			frappe.throw(_("Add at least one DocType."), title=_("Where to Hide"))

	def validate_schedule(self):
		if self.schedule == visibility.SCHEDULE_DAILY:
			if not (self.from_time and self.to_time):
				frappe.throw(_("Set both From Time and To Time."), title=_("When to Hide"))
			self.validate_weekdays()
		elif self.schedule == visibility.SCHEDULE_RANGE:
			if not (self.from_datetime or self.to_datetime):
				frappe.throw(_("Set a From or a To date and time."), title=_("When to Hide"))
			if (
				self.from_datetime
				and self.to_datetime
				and get_datetime(self.to_datetime) <= get_datetime(self.from_datetime)
			):
				frappe.throw(_("To must be after From."), title=_("When to Hide"))

	def validate_weekdays(self):
		if not any(self.get(day) for day in visibility.WEEKDAY_FIELDS):
			frappe.throw(_("Tick at least one day."), title=_("When to Hide"))

	def validate_unique(self, table, field, label):
		seen = set()
		for row in self.get(table):
			value = row.get(field)
			if value in seen:
				frappe.throw(_("{0} {1} is listed more than once.").format(label, frappe.bold(value)))
			seen.add(value)
