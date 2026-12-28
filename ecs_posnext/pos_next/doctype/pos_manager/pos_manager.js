// Copyright (c) 2026, ECS and contributors
// For license information, please see license.txt

// The eye shows the password. A saved one comes to the form as stars: a System Manager may ask
// the server for it, which writes on the record who saw it. The form itself does not change.
function setup_eye(frm) {
	const control = frm.fields_dict.password;
	if (!control?.toggle_password) return;
	const eye = control.toggle_password;
	const show = (visible) => {
		control.$input.attr("type", visible ? "text" : "password");
		eye.html(frappe.utils.icon(visible ? "eye-off" : "eye", "sm"));
	};
	const is_saved = () => String(control.$input.val() || "").includes("*") && !frm.is_new();
	let saved = null;

	show(false);
	eye.toggleClass("hidden", !control.$input.val() || (is_saved() && !frappe.user.has_role("System Manager")));
	eye.off("click").on("click", async () => {
		if (control.$input.attr("type") === "text") {
			// Back to the stars, unless another password was typed over it
			if (saved && control.$input.val() === saved.password) control.$input.val(saved.stars);
			saved = null;
			show(false);
			return;
		}
		if (is_saved()) {
			const stars = control.$input.val();
			const password = await frappe.xcall(
				"ecs_posnext.pos_next.doctype.pos_manager.pos_manager.show_password",
				{ name: frm.doc.name }
			);
			saved = { password, stars };
			control.$input.val(password);
		}
		show(true);
	});
}

frappe.ui.form.on("POS Manager", {
	setup(frm) {
		frm.set_query("user", () => ({ filters: { enabled: 1, user_type: "System User" } }));
	},

	refresh: setup_eye,

	async generate_password(frm) {
		const password = await frappe.xcall(
			"ecs_posnext.pos_next.doctype.pos_manager.pos_manager.generate_password"
		);
		await frm.set_value("password", password);
		setup_eye(frm);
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
