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
        if (!data || !data.doctype) {
            // If no valid data, just use original behavior
            return original_form_viewers_update.call(this, data);
        }

        // Check both global and doctype-specific settings
        Promise.all([
            frappe.db.get_single_value('Ghost Settings', 'hide_document_viewers_globally'),
            frappe.db.get_doc('Ghost Settings')
        ]).then(([hide_global, settings]) => {
            // Check if global hiding is enabled
            let should_hide = hide_global;
            
            // If global hiding is disabled, check doctype-specific settings
            if (!should_hide && settings && settings.doctype_list && settings.doctype_list.length > 0) {
                // Convert to simple array of doctype names
                const doctype_list = settings.doctype_list.map(d => d.doctype_list);
                // Check if current doctype is in the list
                should_hide = doctype_list.includes(data.doctype);
            }
            
            if (should_hide) {
                // If hiding is enabled, empty the users list
                data.users = [];
            } else if (settings && settings.users_list && settings.users_list.length > 0 && data.users && data.users.length > 0) {
                // Filter out specific users if they're in the hidden list
                const hidden_users = settings.users_list.map(u => u.users_list);
                data.users = data.users.filter(user => !hidden_users.includes(user));
            }
            
            // Call the original method with potentially modified data
            original_form_viewers_update.call(this, data);
        }).catch(() => {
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
