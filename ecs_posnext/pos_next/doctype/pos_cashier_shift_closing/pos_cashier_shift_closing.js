// Copyright (c) 2026, ECS and contributors
// For license information, please see license.txt

const DENOMS = ["cash_200_egp", "cash_100_egp", "cash_50_egp", "cash_20_egp", "cash_10_egp", "cash_5_egp", "cash_1_egp"];

frappe.ui.form.on("POS Cashier Shift Closing", {
	refresh(frm) {
		// Blind close: the server sends no figure before Submit, so nothing of it is drawn either.
		const submitted = frm.doc.docstatus > 0;
		[
			"section_cash_movement",
			"section_reveal",
			"section_reconciliation",
			"section_pos_payment_entries",
			"section_transactions",
		].forEach((section) => frm.toggle_display(section, submitted));
		frm.toggle_display("section_cash_withdrawals", submitted && !!(frm.doc.cash_withdrawals || []).length);

		const pending = frm.doc.docstatus === 1 && frm.doc.difference_requires_approval && !frm.doc.approved_by;
		if (!submitted) {
			frm.set_intro(
				__("Enter what you counted: cash by note, and the amount of each other payment method. Check it before Submit, because it cannot be changed after that. The result shows after Submit."),
				"blue"
			);
		} else if (pending) {
			frm.set_intro(
				__("The count differs from the system. The difference needs a reason and an approval before the business day can be closed."),
				"orange"
			);
		}

		if (pending) {
			// Who may approve is set in POS Feature Access (Cash Difference Approval)
			frappe.xcall("ecs_posnext.api.feature_access.get_feature_access").then((features) => {
				if (!features.cash_difference_approval) return;
				frm.add_custom_button(__("Approve Difference"), () => {
					frappe.prompt(
						[{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 }],
						(v) => {
							frappe.call({
								method: "ecs_posnext.pos_next.doctype.pos_cashier_shift_closing.pos_cashier_shift_closing.approve_difference",
								args: { pos_cashier_shift_closing: frm.doc.name, reason: v.reason },
								callback: () => frm.reload_doc(),
							});
						},
						__("Approve Cash Difference"),
						__("Approve")
					);
				}).addClass("btn-warning");
			});
		}
	},
});

// Actual Credit is the sum of the per-payment-method amounts (card, wallet, …).
frappe.ui.form.on("POS Cashier Shift Closing Credit", {
	amount(frm) {
		const total = (frm.doc.credit_counts || []).reduce((sum, row) => sum + (row.amount || 0), 0);
		frm.set_value("actual_credit", total);
	},
});

// Recompute the counted total live as denominations are entered.
DENOMS.forEach((f) => {
	frappe.ui.form.on("POS Cashier Shift Closing", f, (frm) => {
		const total =
			(frm.doc.cash_200_egp || 0) * 200 +
			(frm.doc.cash_100_egp || 0) * 100 +
			(frm.doc.cash_50_egp || 0) * 50 +
			(frm.doc.cash_20_egp || 0) * 20 +
			(frm.doc.cash_10_egp || 0) * 10 +
			(frm.doc.cash_5_egp || 0) * 5 +
			(frm.doc.cash_1_egp || 0) * 1;
		frm.set_value("actual_counted_cash", total);
		// Entering any denomination means the drawer is being counted.
		if (total > 0 && !frm.doc.cash_counted) frm.set_value("cash_counted", 1);
	});
});
