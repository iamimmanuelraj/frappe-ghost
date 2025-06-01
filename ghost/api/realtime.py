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
	Send an empty list of users viewing a document if:
	1. The global setting is enabled, OR
	2. The specific doctype is selected in settings
	Otherwise, pass through the original users
	"""
	# Check if hiding users is enabled globally in Ghost Settings
	hide_global = frappe.db.get_single_value("Ghost Settings", "hide_document_viewers_globally")

	# If global hiding is disabled, check if this specific doctype should be hidden
	hide_for_doctype = False
	if not hide_global and doctype:
		# Get the list of doctypes directly from the Ghost Settings
		settings = frappe.get_cached_doc("Ghost Settings")
		doctype_list = []
		if settings.get("doctype_list"):
			doctype_list = [d.doctype_list for d in settings.doctype_list]
		hide_for_doctype = doctype in doctype_list

	# Hide users if either global setting is on or this doctype is in the list
	hide_users = hide_global or hide_for_doctype

	publish_realtime(
		"doc_viewers",
		{
			"doctype": doctype,
			"docname": docname,
			"users": [] if hide_users else (original_users or []),
		},
		room=f"open_doc:{doctype}/{docname}",
	)
