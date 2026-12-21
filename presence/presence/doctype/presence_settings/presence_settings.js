// Copyright (c) 2026, Immanuel Raj and contributors
// For license information, please see license.txt

frappe.ui.form.on("Presence Settings", {
	refresh(frm) {
		frm.set_query("user", "users", () => ({ filters: { enabled: 1 } }));
		frm.set_query("doctypes", () => ({
			filters: { istable: 0, issingle: 0 },
		}));
	},
});
