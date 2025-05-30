# Copyright (c) 2025, Immanuel Raj and contributors
# For license information, please see license.txt

import frappe
from frappe.realtime import publish_realtime


@frappe.whitelist(allow_guest=True)
def get_user_info():
	"""
	Override frappe's get_user_info to hide user identities when enabled in settings
	"""
	user_type = frappe.session.data.user_type
	# For requests with Bearer tokens, user_type is not set in the session data
	if not user_type:
		user_type = frappe.get_cached_value("User", frappe.session.user, "user_type")

	# Check if hiding users is enabled in Ghost Settings
	hide_users = frappe.db.get_single_value("Ghost Settings", "hide_document_viewers_globally")

	return {
		# Return "Anonymous" only if hiding is enabled, otherwise return real username
		"user": "Anonymous" if hide_users else frappe.session.user,
		"user_type": user_type,
		"installed_apps": frappe.get_installed_apps(),
	}


def hide_doc_viewers(doctype, docname, original_users=None):
	"""
	Send an empty list of users viewing a document if the global setting is enabled
	Otherwise, pass through the original users
	"""
	# Check if hiding users is enabled in Ghost Settings
	hide_users = frappe.db.get_single_value("Ghost Settings", "hide_document_viewers_globally")

	publish_realtime(
		"doc_viewers",
		{
			"doctype": doctype,
			"docname": docname,
			"users": [] if hide_users else (original_users or []),
		},
		room=f"open_doc:{doctype}/{docname}",
	)
