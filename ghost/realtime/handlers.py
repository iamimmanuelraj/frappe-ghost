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

		# If global hiding is enabled, hide all users
		if hide_global:
			should_hide = True
			hide_all_users = True
		else:
			# Get the settings doc to check doctype-specific and user-specific settings
			settings = frappe.get_cached_doc("Ghost Settings")

			# Check if this specific doctype should be hidden
			hide_for_doctype = False
			if args.doctype and settings.get("doctype_list"):
				doctype_list = [d.doctype_list for d in settings.doctype_list]
				invert_doctype_selection = settings.get("invert_doctype_list_selection")

				# If invert is enabled, hide all doctypes EXCEPT those in the list
				# If invert is disabled, hide ONLY the doctypes in the list
				if invert_doctype_selection:
					hide_for_doctype = args.doctype not in doctype_list
				else:
					hide_for_doctype = args.doctype in doctype_list

			# When doctype is in the list, we hide all users for that doctype
			if hide_for_doctype:
				should_hide = True
				hide_all_users = True
			else:
				# Check for specific users to hide
				should_hide = False
				hide_all_users = False

				# Get list of users that should be hidden
				hidden_users = []
				if settings.get("users_list"):
					hidden_users = [u.users_list for u in settings.users_list]
					invert_users_selection = settings.get("invert_users_list_selection")

					# If we have hidden_users and the socket contains user information
					# Store hidden_users and invert_users_selection for later use when filtering user lists
					args.hidden_users = hidden_users
					args.invert_users_selection = invert_users_selection
	except Exception:
		should_hide = False

	if should_hide and hide_all_users:
		# If hiding is enabled for all users, emit empty user list
		socket.nsp.to(room).emit(
			"doc_viewers",
			{
				"doctype": args.doctype,
				"docname": args.docname,
				"users": [],  # Empty list hides all viewers
			},
		)
	else:
		# If hiding is disabled or we're only hiding specific users,
		# use original notification behavior but filter out hidden users if needed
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

		# Store the original function to call later
		original_function = original_notify

		# Create a wrapper function that can filter users if needed
		def filtered_notify(args):
			# If we have hidden_users, we need to intercept and filter the notification
			if hasattr(args, "hidden_users") and args.hidden_users:
				# This is a socket.io handler, so we need to extract users from the socket message
				socket = args.socket
				room = f"open_doc:{args.doctype}/{args.docname}"

				# Get all users in this room
				try:
					users = (
						list(socket.socketio.server.rooms[socket.sid][room])
						if room in socket.socketio.server.rooms.get(socket.sid, {})
						else []
					)

					# Check if we should invert the users list
					invert_users_selection = getattr(args, "invert_users_selection", False)

					if invert_users_selection:
						# If invert is enabled, show only users in the hidden_users list
						users = [user for user in users if user in args.hidden_users]
					else:
						# If invert is disabled, hide users in the hidden_users list
						users = [user for user in users if user not in args.hidden_users]

					# Send filtered user list
					socket.nsp.to(room).emit(
						"doc_viewers",
						{
							"doctype": args.doctype,
							"docname": args.docname,
							"users": users,
						},
					)
				except Exception:
					# If any error, fall back to original function
					original_function(args)
			else:
				# If no hidden users, just call the original function
				original_function(args)

		# Set the notify function to our filtered version
		args.original_notify = filtered_notify

		# Call the main function
		notify_doc_viewers(args)

	# Override with our custom version that checks settings
	if original_notify:
		socket._module_handlers.get("frappe").notify_subscribed_doc_users = custom_notify_handler

	return
