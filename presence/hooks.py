app_name = "presence"
app_title = "Presence"
app_publisher = "Immanuel Raj"
app_description = "Control who shows up as viewing a document: hide users from the live viewer list and view history, by user, DocType and schedule."
app_email = "iamimmanuelraj@gmail.com"
app_license = "agpl-3.0"
app_logo_url = "/assets/presence/images/presence-logo.svg"
app_home = "/desk/presence-settings"

# Installation
# ------------
# Copies settings over from the Ghost app, which Presence replaces.

after_install = "presence.install.after_install"

# Apps
# ------------------

add_to_apps_screen = [
	{
		"name": app_name,
		"logo": app_logo_url,
		"title": app_title,
		"route": app_home,
		"has_permission": "presence.api.has_app_permission",
	}
]

# Document Events
# ---------------
# Views by hidden users are not kept in View Log, so they never show in a form's
# "viewed by" history, the View Log list, reports, the REST API or the SDKs.

doc_events = {
	"View Log": {
		"after_insert": "presence.events.view_log.after_insert",
	},
}

# Realtime
# --------
# The live "who's viewing" list is filtered by the app's realtime handlers:
# presence/realtime/handlers.py for Frappe's Python realtime server and
# realtime/handlers.js (at the root of this repository) for the Node server.
# Both are loaded by Frappe itself; no hook is needed here.
