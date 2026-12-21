# Copyright (c) 2026, Immanuel Raj and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class PresenceUser(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from_time: DF.Time | None
		parent: DF.Data
		parentfield: DF.Data
		parenttype: DF.Data
		to_time: DF.Time | None
		user: DF.Link
	# end: auto-generated types

	pass
