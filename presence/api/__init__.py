# Copyright (c) 2026, Immanuel Raj and contributors
# For license information, please see license.txt

import frappe

from presence import visibility


def has_app_permission() -> bool:
	"""Show Presence on the apps screen to users who can manage its settings."""
	return frappe.has_permission(visibility.SETTINGS, ptype="write")


@frappe.whitelist(methods=["GET"])
def get_my_status() -> dict:
	"""Whether the current user is hidden right now, per feature.

	For apps built on the JS or React SDK that want to show a "you are hidden"
	badge. A user can only ask about themselves."""
	user = frappe.session.user
	doctype = frappe.form_dict.get("doctype") or None
	return {feature: visibility.is_hidden(user, feature, doctype=doctype) for feature in visibility.FEATURES}
