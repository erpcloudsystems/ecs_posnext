// Copyright (c) 2026, ECS and contributors
// For license information, please see license.txt

// The eye shows a password that was just typed or generated. A saved one comes back as stars and
// stays hidden, from the administrator too: it stands for the manager's signature.
function toggle_eye(frm) {
	const control = frm.fields_dict.password;
	if (!control?.toggle_password) return;
	const value = String(control.$input.val() || "");
	const readable = Boolean(value) && !value.includes("*");
	control.toggle_password.toggleClass("hidden", !readable);
	if (!readable && control.$input.attr("type") === "text") control.toggle_password.trigger("click");
}

frappe.ui.form.on("POS Manager", {
	setup(frm) {
		frm.set_query("user", () => ({ filters: { enabled: 1, user_type: "System User" } }));
	},

	refresh: toggle_eye,
	password: toggle_eye,

	async generate_password(frm) {
		const password = await frappe.xcall(
			"ecs_posnext.pos_next.doctype.pos_manager.pos_manager.generate_password"
		);
		await frm.set_value("password", password);
		toggle_eye(frm);
		const dialog = new frappe.ui.Dialog({
			title: __("New Manager Password"),
			fields: [
				{ fieldname: "password", fieldtype: "Data", label: __("Password"), read_only: 1, default: password },
				{
					fieldname: "note",
					fieldtype: "HTML",
					options: `<p class="text-muted small">${__(
						"Give it to the manager now: it is not shown again. It works after you save."
					)}</p>`,
				},
			],
			primary_action_label: __("Copy"),
			primary_action() {
				frappe.utils.copy_to_clipboard(password);
				dialog.hide();
			},
		});
		dialog.show();
	},
});
