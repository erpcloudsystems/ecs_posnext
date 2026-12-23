# Copyright (c) 2026, ECS and contributors
# For license information, please see license.txt
"""Returns of one business day, for the Return Orders screen: what came back and where it went,
why, who approved it and how the customer was refunded. Read only."""

import frappe
from frappe.utils import cstr, flt, time_diff_in_seconds

from ecs_posnext.api.feature_access import require_feature

FEATURE = "return_orders"
# Everyone else sees the returns of their own branch
ALL_BRANCHES_ROLES = {
	"System Manager",
	"POSNext Administrator",
	"POSNext Operations Manager",
	"Call center manager",
	"Deputy Call Center Manager",
	"Call center supervisor",
	"CallCenterAgent",
}
# The returns of an order and its additions are saved in one request
SAME_RETURN_SECONDS = 60


@frappe.whitelist()
def get_return_orders(target_date=None):
	"""Returns made on a business day (the current one by default), newest first. The returns of
	an order's additions, made with it, are in its `supplements`."""
	require_feature(FEATURE)
	from ecs_posnext.api.completed_orders import _day_window
	from ecs_posnext.api.invoices import _get_user_branch_filter_info

	day, start, end = _day_window(target_date)
	conditions = [
		"si.docstatus = 1",
		"si.is_return = 1",
		"si.posting_date BETWEEN %(from_date)s AND %(to_date)s",
		"TIMESTAMP(si.posting_date, si.posting_time) BETWEEN %(start)s AND %(end)s",
	]
	params = {"from_date": start.date(), "to_date": end.date(), "start": start, "end": end}
	branch, is_call_center = _get_user_branch_filter_info()
	user = frappe.session.user
	if not (is_call_center or user == "Administrator" or ALL_BRANCHES_ROLES & set(frappe.get_roles(user))):
		conditions.append("si.branch = %(branch)s")
		params["branch"] = branch or "___NONE___"

	rows = frappe.db.sql(
		f"""SELECT si.name, si.custom_number_order, si.return_against, si.creation, si.owner,
			si.posting_date, si.posting_time, si.customer_name, si.branch, si.remarks,
			ABS(si.grand_total) AS total, si.outstanding_amount,
			si.custom_cancelled_by_manager AS approved_by, si.custom_cancel_time AS approved_at,
			si.custom_return_source AS source,
			o.custom_number_order AS original_number, o.outstanding_amount AS original_outstanding,
			COALESCE(NULLIF(o.custom_order_type, ''), si.custom_order_type) AS order_type,
			COALESCE(NULLIF(o.custom_unique_talbat_number, ''), si.custom_unique_talbat_number) AS unique_number,
			COALESCE(NULLIF(o.custom_parent_order, ''), si.return_against) AS root,
			COALESCE(cust.mobile_no, '') AS mobile_no
		FROM `tabSales Invoice` si
			LEFT JOIN `tabSales Invoice` o ON o.name = si.return_against
			LEFT JOIN `tabCustomer` cust ON cust.name = si.customer
		WHERE {" AND ".join(conditions)}
		ORDER BY si.creation""",
		params,
		as_dict=True,
	)
	if rows:
		_add_details(rows)
	return {"date": str(day), "rows": _group(rows)}


def _add_details(rows):
	names = [r.name for r in rows]
	items, refunds = {}, {}
	for i in frappe.get_all(
		"Sales Invoice Item",
		filters={"parent": ["in", names], "parenttype": "Sales Invoice"},
		fields=["parent", "item_code", "item_name", "qty", "amount", "custom_return_handling as handling",
			"custom_contents_handling as contents"],
		order_by="idx",
	):
		items.setdefault(i.parent, []).append(
			{"item_name": i.item_name or i.item_code, "qty": abs(flt(i.qty)), "amount": abs(flt(i.amount)),
			 "handling": i.handling or "",
			 # A meal split between stock and wastage: where each content went
			 "contents": frappe.parse_json(i.contents) if i.contents else []}
		)
	for p in frappe.get_all(
		"Sales Invoice Payment",
		filters={"parent": ["in", names], "parenttype": "Sales Invoice", "amount": ["!=", 0]},
		fields=["parent", "mode_of_payment", "amount"],
		order_by="idx",
	):
		refunds.setdefault(p.parent, []).append({"mode": p.mode_of_payment, "amount": abs(flt(p.amount))})

	# Charged to an employee: the entry that took the items out of stock names them
	charged = {
		e.custom_wastage_invoice: e.custom_employee
		for e in frappe.get_all(
			"Stock Entry",
			filters={"custom_wastage_invoice": ["in", names], "docstatus": 1, "custom_employee": ["is", "set"]},
			fields=["custom_wastage_invoice", "custom_employee"],
		)
	}
	employees = _titles("Employee", "employee_name", charged.values())

	# A return approved on Need My Action: who asked for it, and who approved it
	requests = {}
	for doctype in ("Branch Return Approval", "Delivery Return Request"):
		for q in frappe.get_all(
			doctype, filters={"return_invoice": ["in", names], "status": "Approved"},
			fields=["return_invoice", "requested_by", "approved_by"],
		):
			requests[q.return_invoice] = q
	users = _titles(
		"User", "full_name", [r.owner for r in rows] + [u for q in requests.values() for u in (q.requested_by, q.approved_by)]
	)

	for r in rows:
		request = requests.get(r.name)
		r["items"] = items.get(r.name, [])
		r.refunds = refunds.get(r.name, [])
		# Nothing handed back, but a balance left in the customer's favour
		r.customer_credit = int(not r.refunds and min(flt(r.outstanding_amount), flt(r.original_outstanding)) < -0.01)
		r.employee = employees.get(charged.get(r.name), "")
		r.made_by = users.get(request.requested_by if request else r.owner, "")
		r.approved_by = r.approved_by or (users.get(request.approved_by, "") if request else "")
		reason = cstr(r.pop("remarks")).strip()
		r.reason = "" if reason == "No Remarks" else reason


def _titles(doctype, fieldname, names):
	names = list({n for n in names if n})
	if not names:
		return {}
	found = {
		d.name: d.title
		for d in frappe.get_all(doctype, filters={"name": ["in", names]}, fields=["name", f"{fieldname} as title"])
	}
	return {n: found.get(n) or n for n in names}


def _group(rows):
	"""Put the returns of additions under the return of their order. An order returned again
	later is a return of its own."""
	groups, latest = [], {}
	for r in rows:  # oldest first
		group = latest.get(r.root)
		if group and time_diff_in_seconds(r.creation, group[-1].creation) <= SAME_RETURN_SECONDS:
			group.append(r)
		else:
			group = latest[r.root] = [r]
			groups.append(group)
	out = []
	for group in reversed(groups):
		group.sort(key=lambda r: r.return_against != r.root)
		main, *rest = group
		main.is_addition = int(main.return_against != main.root)
		main.supplements = rest
		for r in rest:
			r.reason = r.reason or main.reason
			r.approved_by = r.approved_by or main.approved_by
		out.append(main)
	return out
