# Copyright (c) 2026, ECS and contributors
# For license information, please see license.txt
"""One order (or return) with everything the View window shows, for every POS screen. Read only."""

import frappe
from frappe import _
from frappe.utils import cstr, flt

from ecs_posnext.api.branch_scope import own_branches


@frappe.whitelist()
def get_order_view(invoice_name):
	"""The invoice, plus an `order` part: what it is, who took it, what was really received and
	what is still due, its additions and what came back of it."""
	if not invoice_name or not frappe.db.exists("Sales Invoice", invoice_name):
		frappe.throw(_("Invoice {0} does not exist").format(invoice_name))
	invoice = frappe.get_doc("Sales Invoice", invoice_name)
	if not frappe.has_permission("Sales Invoice", "read", doc=invoice):
		# A branch dispatcher works on its orders without a right on Sales Invoice
		own = own_branches()
		if own is not None and invoice.branch not in own:
			frappe.throw(_("You don't have permission to view this invoice"), frappe.PermissionError)

	data = invoice.as_dict()
	data.order = _return_part(invoice) if invoice.is_return else _sale_part(invoice)
	data.order.update(_common_part(invoice))
	return data


def _common_part(invoice):
	customer = frappe.db.get_value(
		"Customer", invoice.customer, ["mobile_no", "custom_other_mobile_no"], as_dict=True
	) or {}
	mobiles = [invoice.get("contact_mobile") or customer.get("mobile_no"), customer.get("custom_other_mobile_no")]
	return {
		"number": invoice.get("custom_number_order"),
		"type": invoice.get("custom_order_type"),
		"branch": invoice.get("branch"),
		"table": invoice.get("custom_table_no") or invoice.get("custom_table_number"),
		"unique_number": invoice.get("custom_unique_talbat_number"),
		"mobile": " / ".join(dict.fromkeys(m for m in mobiles if m)),
		"note": invoice.get("posa_notes"),
		# Delivery fee, taxes… each by its own name
		"charges": [
			{"label": cstr(row.description or row.account_head), "amount": flt(row.tax_amount_after_discount_amount)}
			for row in invoice.get("taxes") or []
			if flt(row.tax_amount_after_discount_amount)
		],
	}


def _sale_part(invoice):
	from ecs_posnext.api.payment_change import get_paid_by_mode

	parent = invoice.get("custom_parent_order")
	additions = frappe.get_all(
		"Sales Invoice",
		filters={"custom_parent_order": invoice.name, "docstatus": 1, "is_return": 0, "name": ["!=", invoice.name]},
		fields=["name", "custom_number_order as number", "grand_total", "outstanding_amount"],
		order_by="creation",
	)
	paid = {}
	for doc in [invoice] + [frappe.get_doc("Sales Invoice", a.name) for a in additions]:
		for mode, amount in get_paid_by_mode(doc).items():
			paid[mode] = paid.get(mode, 0) + amount
		if doc is not invoice:
			next(a for a in additions if a.name == doc.name)["items"] = [_item(row) for row in doc.items]

	names = [invoice.name] + [a.name for a in additions]
	returned, returned_total = _returned(names)
	for addition in additions:
		for row in addition["items"]:
			row["returned"] = returned.get(row["name"], 0)

	return frappe._dict(
		additions=additions,
		returned=returned,
		returned_total=returned_total,
		payments=[{"mode_of_payment": m, "amount": flt(a, 2)} for m, a in paid.items()],
		total=flt(invoice.grand_total) + sum(flt(a.grand_total) for a in additions),
		# A draft is not a debt yet: it waits on Need My Action
		due=(max(flt(invoice.outstanding_amount), 0) if invoice.docstatus == 1 else 0)
		+ sum(max(flt(a.outstanding_amount), 0) for a in additions),
		driver=_driver([n for n in (invoice.name, parent) if n]),
		original=_label(parent) if parent and parent != invoice.name else None,
		made_by=_user(invoice.owner),
	)


def _return_part(invoice):
	from ecs_posnext.api.return_orders import _add_details

	row = frappe._dict(
		name=invoice.name,
		owner=invoice.owner,
		approved_by=invoice.get("custom_cancelled_by_manager"),
		outstanding_amount=invoice.outstanding_amount,
		original_outstanding=0,
		remarks=invoice.remarks,
	)
	if invoice.return_against:
		row.original_outstanding = frappe.db.get_value("Sales Invoice", invoice.return_against, "outstanding_amount")
	_add_details([row])
	return frappe._dict(
		handling=[{"handling": i["handling"], "contents": i["contents"]} for i in row["items"]],
		payments=[{"mode_of_payment": r["mode"], "amount": -r["amount"]} for r in row.refunds],
		customer_credit=row.customer_credit,
		original=_label(invoice.return_against),
		made_by=row.made_by,
		approved_by=row.approved_by,
		employee=row.employee,
		reason=row.reason,
		total=flt(invoice.grand_total),
		due=0,
	)


def _item(row):
	return {
		field: row.get(field)
		for field in ("name", "item_code", "item_name", "qty", "rate", "discount_percentage", "amount", "custom_selected_components")
	}


def _returned(names):
	"""({original row: quantity that came back}, total given back) over the submitted returns."""
	returns = frappe.get_all(
		"Sales Invoice",
		filters={"return_against": ["in", names], "docstatus": 1, "is_return": 1},
		fields=["name", "grand_total"],
	)
	if not returns:
		return {}, 0
	rows = frappe.get_all(
		"Sales Invoice Item",
		filters={"parent": ["in", [r.name for r in returns]], "parenttype": "Sales Invoice"},
		fields=["sales_invoice_item", "qty"],
	)
	back = {}
	for row in rows:
		if row.sales_invoice_item:
			back[row.sales_invoice_item] = back.get(row.sales_invoice_item, 0) + abs(flt(row.qty))
	return back, sum(abs(flt(r.grand_total)) for r in returns)


def _driver(names):
	driver = frappe.get_all(
		"Delivery Assignment",
		filters={"order_reference": ["in", names], "status": ["not in", ["Failed", "Returned"]], "docstatus": ["!=", 2]},
		pluck="driver",
		order_by="creation desc",
		limit=1,
	)
	return (frappe.db.get_value("Driver", driver[0], "full_name") or driver[0]) if driver and driver[0] else None


def _label(name):
	number = frappe.db.get_value("Sales Invoice", name, "custom_number_order") if name else None
	return f"{number} ({name})" if number else name


def _user(user):
	return frappe.db.get_value("User", user, "full_name") or user
