# Copyright (c) 2026, ECS and contributors
"""POS Coupon: fill the new Free Delivery fields of existing compensation coupons from their
Compensation Coupon Request (Include Delivery Fees → Free Delivery, Fees Amount → Free
Delivery Up To), so the POS coupon list marks them. Their Name / Reason stays empty: older
requests did not ask for one. Idempotent.
"""

import frappe


def execute():
	if not frappe.get_meta("POS Coupon").has_field("free_delivery"):
		return
	for req in frappe.get_all(
		"Compensation Coupon Request",
		filters={"include_fees": 1, "pos_coupon": ["is", "set"]},
		fields=["pos_coupon", "fees_amount"],
	):
		if frappe.db.exists("POS Coupon", req.pos_coupon) and not frappe.db.get_value(
			"POS Coupon", req.pos_coupon, "free_delivery"
		):
			frappe.db.set_value(
				"POS Coupon", req.pos_coupon,
				{"free_delivery": 1, "free_delivery_amount": req.fees_amount or 0},
				update_modified=False,
			)
	frappe.db.commit()
