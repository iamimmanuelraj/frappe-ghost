"""
Custom Socket.io handlers for Ghost app to enhance privacy
by overriding the default Frappe socket.io behavior
"""

import frappe


def notify_doc_viewers(args):
	"""Override Frappe's doc_viewers notification based on Ghost Settings"""
	if not (args and args.doctype and args.docname):
		return

	socket = args.socket
	room = f"open_doc:{args.doctype}/{args.docname}"

	# Check if hiding users is enabled in Ghost Settings
	try:
		hide_global = frappe.db.get_single_value("Ghost Settings", "hide_document_viewers_globally")

		# If global hiding is disabled, check if this specific doctype should be hidden
		hide_for_doctype = False
		if not hide_global and args.doctype:
			# Get the list of doctypes directly from the Ghost Settings
			settings = frappe.get_cached_doc("Ghost Settings")
			doctype_list = []
			if settings.get("doctype_list"):
				doctype_list = [d.doctype_list for d in settings.doctype_list]
			hide_for_doctype = args.doctype in doctype_list

		# Hide users if either global setting is on or this doctype is in the list
		should_hide = hide_global or hide_for_doctype
	except Exception:
		should_hide = False

	if should_hide:
		# If hiding is enabled, emit empty user list
		socket.nsp.to(room).emit(
			"doc_viewers",
			{
				"doctype": args.doctype,
				"docname": args.docname,
				"users": [],  # Empty list hides all viewers
			},
		)
	else:
		# If hiding is disabled, use original notification behavior
		original_notify = getattr(args, "original_notify", None)
		if original_notify:
			original_notify(args)


def handlers(socket):
	"""Register Ghost app's custom socket.io handlers"""
	# Store reference to original notify_subscribed_doc_users
	original_notify = socket._module_handlers.get("frappe").notify_subscribed_doc_users

	# Create a custom handler with access to the original
	def custom_notify_handler(args):
		args.original_notify = original_notify
		notify_doc_viewers(args)

	# Override with our custom version that checks settings
	if original_notify:
		socket._module_handlers.get("frappe").notify_subscribed_doc_users = custom_notify_handler

	return
