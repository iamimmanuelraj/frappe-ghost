# Copyright (c) 2026, Immanuel Raj and contributors
# For license information, please see license.txt

import frappe

from presence import visibility


def after_insert(doc, method=None):
	"""Drop a View Log entry when its viewer is hidden from view history.

	Runs for every insert route, including Frappe's deferred inserts on read
	replicas, and judges the schedule by the moment the view happened. The row is
	removed with a plain delete, so no Deleted Document copy is kept either, and
	the realtime list_update that would name the viewer is not sent."""
	if visibility.is_hidden(
		doc.viewed_by or doc.owner,
		visibility.FEATURE_VIEW_HISTORY,
		doctype=doc.reference_doctype,
		at=doc.creation,
	):
		doc.flags.notify_update = False
		frappe.db.delete("View Log", {"name": doc.name})
