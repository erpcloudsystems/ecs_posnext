# Copyright (c) 2026, ECS and contributors
"""Repair coupon history after moving coupon bookkeeping to the invoice submit hook.

1. Missing redemptions: a coupon marked used with fewer POS Coupon Redemptions than uses
   (Call Center drafts approved later were counted but never recorded). The order is
   the customer's invoice with a discount, not already linked to a redemption, within
   2 days of the coupon's last use — or, for older coupons that never recorded a last
   use, anywhere in the coupon's validity — preferring a discount equal to the coupon's
   value, then the closest in time. An order that was cancelled since is recorded as a
   returned redemption and its use given back.
2. Returned orders: a redemption whose order was fully returned or cancelled is marked
   returned and its use given back.
3. Balances: an amount coupon's balance = its value minus what its (not returned)
   redemptions took. A coupon with uses that could not be matched to an order is left
   closed (balance 0) rather than reopened on a guess.
4. "Include Fees" coupons minted with the fee added to their value, and not used yet:
   the fee is taken out — checkout now waives that order's delivery fee instead.

Idempotent. Unmatched coupons are listed in one Error Log ("Coupon backfill – unmatched").
Run `run(dry_run=True)` from the console to see what it would change.
"""

import frappe
from frappe.utils import add_days, cint, flt, get_datetime


def execute():
	run(dry_run=False)


def run(dry_run=True):
	report = {"redemptions_added": [], "unmatched": [], "returned": [], "balances": [], "fees_removed": []}
	if not frappe.db.table_exists("POS Coupon Redemption"):
		return report
	has_returned = frappe.db.has_column("POS Coupon Redemption", "returned")
	has_balance = frappe.db.has_column("POS Coupon", "balance")

	coupons = frappe.get_all(
		"POS Coupon",
		filters={"used": [">", 0]},
		fields=["name", "coupon_code", "customer", "discount_type", "discount_amount", "discount_percentage",
			"used", "last_used_on", "valid_from", "valid_upto", "creation"],
	)
	linked = set(frappe.get_all("POS Coupon Redemption", pluck="invoice_name"))

	# 1. missing redemptions
	for c in coupons:
		have = frappe.db.count("POS Coupon Redemption", {"coupon": c.name})
		missing = cint(c.used) - have
		while missing > 0:
			inv = _find_invoice(c, linked)
			if not inv:
				report["unmatched"].append(c.coupon_code)
				break
			given = flt(inv.discount_amount)
			if c.discount_type == "Amount":
				given = min(given, flt(c.discount_amount))
			report["redemptions_added"].append((c.coupon_code, inv.name, given, "cancelled" if inv.docstatus == 2 else ""))
			linked.add(inv.name)
			if not dry_run:
				red = frappe.get_doc({
					"doctype": "POS Coupon Redemption",
					"coupon": c.name,
					"coupon_code": c.coupon_code,
					"customer": inv.customer,
					"customer_name": inv.customer_name,
					"invoice_doctype": "Sales Invoice",
					"invoice_name": inv.name,
					"redeemed_on": inv.creation,
					"discount_type": c.discount_type,
					"discount_percentage": c.discount_percentage,
					"discount_amount": given,
				}).insert(ignore_permissions=True)
				if inv.docstatus == 2 and has_returned:
					# used on an order that was cancelled: the customer gets it back
					red.db_set({"returned": 1, "returned_on": get_datetime()}, update_modified=False)
					frappe.db.set_value("POS Coupon", c.name, "used", max(cint(
						frappe.db.get_value("POS Coupon", c.name, "used")) - 1, 0), update_modified=False)
			missing -= 1

	# 2. returned / cancelled orders give the coupon back
	from ecs_posnext.api.coupon_redemption import _fully_returned
	fields = ["name", "coupon", "invoice_name", "coupon_code"] + (["returned"] if has_returned else [])
	for red in frappe.get_all("POS Coupon Redemption", fields=fields):
		if has_returned and red.returned:
			continue
		docstatus = frappe.db.get_value("Sales Invoice", red.invoice_name, "docstatus")
		if docstatus == 2 or (docstatus == 1 and _fully_returned(red.invoice_name)):
			ret = frappe.db.get_value(
				"Sales Invoice", {"return_against": red.invoice_name, "is_return": 1, "docstatus": 1},
				"name", order_by="creation desc",
			)
			report["returned"].append((red.coupon_code or red.coupon, red.invoice_name, ret or "cancelled"))
			if not dry_run and has_returned:
				frappe.db.set_value("POS Coupon Redemption", red.name,
					{"returned": 1, "return_invoice": ret, "returned_on": get_datetime()}, update_modified=False)
				used = cint(frappe.db.get_value("POS Coupon", red.coupon, "used"))
				frappe.db.set_value("POS Coupon", red.coupon, "used", max(used - 1, 0), update_modified=False)

	# 4. fee no longer part of the value of unused "Include Fees" coupons (before balances)
	for req in frappe.get_all(
		"Compensation Coupon Request",
		filters={"include_fees": 1, "pos_coupon": ["is", "set"], "discount_type": "Amount", "fees_amount": [">", 0]},
		fields=["pos_coupon", "discount_value", "fees_amount"],
	):
		c = frappe.db.get_value("POS Coupon", req.pos_coupon, ["name", "coupon_code", "discount_amount", "used"], as_dict=True)
		if not c or cint(c.used) or abs(flt(c.discount_amount) - flt(req.discount_value) - flt(req.fees_amount)) > 0.01:
			continue
		report["fees_removed"].append((c.coupon_code, flt(c.discount_amount), flt(req.discount_value)))
		if not dry_run:
			frappe.db.set_value("POS Coupon", c.name, "discount_amount", flt(req.discount_value), update_modified=False)

	# 3. balances of amount coupons
	if has_balance or dry_run:
		for c in frappe.get_all("POS Coupon", filters={"discount_type": "Amount"},
				fields=["name", "coupon_code", "discount_amount", "used"] + (["balance"] if has_balance else [])):
			value = flt(c.discount_amount)
			if not dry_run:
				value = flt(frappe.db.get_value("POS Coupon", c.name, "discount_amount"))
			reds = frappe.get_all("POS Coupon Redemption", filters={"coupon": c.name},
				fields=["discount_amount"] + (["returned"] if has_returned else []))
			live = [r for r in reds if not (has_returned and r.returned)]
			used = cint(c.used) - (0 if not dry_run else len([x for x in report["returned"] if x[0] == c.coupon_code]))
			if used > len(live):
				balance = 0.0  # uses we could not match to an order: keep it closed
			else:
				balance = max(value - sum(flt(r.discount_amount) for r in live), 0.0)
			if not has_balance or abs(flt(c.get("balance")) - balance) > 0.005:
				report["balances"].append((c.coupon_code, balance))
				if not dry_run:
					frappe.db.set_value("POS Coupon", c.name, "balance", balance, update_modified=False)

	if report["unmatched"] and not dry_run:
		frappe.log_error(
			title="Coupon backfill – unmatched",
			message="Coupons marked used whose order could not be found (left as they are): "
			+ ", ".join(sorted(set(report["unmatched"]))),
		)
	if not dry_run:
		frappe.db.commit()
	return report


def _find_invoice(coupon, linked):
	"""The customer's discounted order this coupon was used on, not already linked.

	Window: 2 days around the coupon's last use, or — for coupons from before the last use
	was recorded — from its issue to its expiry. An exact discount (the coupon's value)
	wins, then the closest in time. Cancelled orders count: the coupon was spent on them.
	"""
	if coupon.last_used_on:
		anchor = get_datetime(coupon.last_used_on)
		start, end = add_days(anchor, -2), add_days(anchor, 2)
	else:
		anchor = get_datetime(coupon.valid_from or coupon.creation)
		start = add_days(get_datetime(coupon.creation), -1)
		end = add_days(get_datetime(coupon.valid_upto), 1) if coupon.valid_upto else add_days(anchor, 60)
	rows = frappe.get_all(
		"Sales Invoice",
		filters={
			"customer": coupon.customer,
			"docstatus": [">", 0],
			"is_return": 0,
			"discount_amount": [">", 0],
			"creation": ["between", [start, end]],
		},
		fields=["name", "customer", "customer_name", "discount_amount", "creation", "docstatus"],
	)
	rows = [r for r in rows if r.name not in linked]
	if not rows:
		return None
	value = flt(coupon.discount_amount) if coupon.discount_type == "Amount" else None

	def rank(r):
		exact = 0 if value is not None and abs(flt(r.discount_amount) - value) < 0.01 else 1
		return (exact, r.docstatus != 1, abs((get_datetime(r.creation) - anchor).total_seconds()))

	return min(rows, key=rank)
