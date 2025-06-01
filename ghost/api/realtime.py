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
	Otherwise, pass through the original users (possibly filtering out specific hidden users)
	"""
	# Check if hiding users is enabled globally in Ghost Settings
	hide_global = frappe.db.get_single_value("Ghost Settings", "hide_document_viewers_globally")

	# If global hiding is enabled, hide all users
	if hide_global:
		hide_all_users = True
	else:
		# Get the settings doc to check doctype-specific and user-specific settings
		settings = frappe.get_cached_doc("Ghost Settings")

		# Check if this specific doctype should be hidden
		hide_for_doctype = False
		if doctype and settings.get("doctype_list"):
			doctype_list = [d.doctype_list for d in settings.doctype_list]
			invert_doctype_selection = settings.get("invert_doctype_list_selection")

			# If invert is enabled, hide all doctypes EXCEPT those in the list
			# If invert is disabled, hide ONLY the doctypes in the list
			if invert_doctype_selection:
				hide_for_doctype = doctype not in doctype_list
			else:
				hide_for_doctype = doctype in doctype_list

		# When doctype is in the list, we hide all users for that doctype
		hide_all_users = hide_for_doctype

		# If we're not hiding all users, check for specific users to hide
		if not hide_all_users and original_users:
			# Get list of users that should be hidden
			hidden_users = []
			if settings.get("users_list"):
				hidden_users = [u.users_list for u in settings.users_list]
				invert_users_selection = settings.get("invert_users_list_selection")

				# Filter the user list based on the invert flag
				if original_users:
					if invert_users_selection:
						# If invert is enabled, show only users in the hidden_users list
						original_users = [user for user in original_users if user in hidden_users]
					else:
						# If invert is disabled, hide users in the hidden_users list
						original_users = [user for user in original_users if user not in hidden_users]

	# Create the users list based on settings
	users_to_show = [] if hide_all_users else (original_users or [])

	publish_realtime(
		"doc_viewers",
		{
			"doctype": doctype,
			"docname": docname,
			"users": users_to_show,
		},
		room=f"open_doc:{doctype}/{docname}",
	)
