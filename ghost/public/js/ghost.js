/**
 * Ghost app frontend JavaScript to enhance privacy in Frappe
 */

frappe.provide("ghost");

// Override the form_viewers update to respect the hide_document_viewers_globally setting
ghost.setup_privacy_features = function() {
    // Store original update_users method
    const original_form_viewers_update = frappe.ui.form.FormViewers.prototype.update_users;
    
    // Replace with our custom version that checks settings
    frappe.ui.form.FormViewers.prototype.update_users = function(data) {
        // Check the Ghost Settings
        frappe.db.get_single_value('Ghost Settings', 'hide_document_viewers_globally')
            .then(hide_users => {
                if (hide_users) {
                    // If hiding is enabled, empty the users list
                    data.users = [];
                }
                // Call the original method with potentially modified data
                original_form_viewers_update.call(this, data);
            })
            .catch(() => {
                // If error fetching settings, just use original behavior
                original_form_viewers_update.call(this, data);
            });
            
        // Return a promise to maintain API compatibility
        return Promise.resolve();
    };
};

// Initialize Ghost app features when Frappe is ready
$(document).ready(function() {
    if (frappe && frappe.ui && frappe.ui.form && frappe.ui.form.FormViewers) {
        ghost.setup_privacy_features();
    } else {
        // If FormViewers isn't available yet, wait for it
        $(document).on("desk_ready", function() {
            ghost.setup_privacy_features();
        });
    }
});
