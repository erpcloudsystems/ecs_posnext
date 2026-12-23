# Copyright (c) 2026, ECS and contributors
# For license information, please see license.txt
"""Finished orders of one business day, for the Complete Orders screen.

All Orders is where open work is followed; an order moves here when nothing is left to do on
it: paid with its additions, and handed over (the kitchen closed it, or it was delivered). An
order returned whole is not a completed order. Read only.
"""

from datetime import datetime, timedelta

import frappe
from frappe.utils import flt, get_datetime, get_time, getdate, now_datetime

DELIVERY_TYPES = ("Delivery", "Talabat")


@frappe.whitelist()
def get_completed_orders(target_date=None):
	"""Orders finished on a business day (the current one by default), newest first.

	Each order carries its additions in `supplements`. Call Center sees every branch, others
	their own."""
	from ecs_posnext.api.invoices import (
		ALL_ORDERS_FIELDS,
		_enrich_all_orders,
		_fully_returned_sql,
		_get_user_branch_filter_info,
	)

	day, start, end = _day_window(target_date)
	branch, is_call_center = _get_user_branch_filter_info()
	conditions = [
		"si.docstatus = 1",
		"IFNULL(si.is_return, 0) = 0",
		"si.posting_date BETWEEN %(from_date)s AND %(to_date)s",
		"TIMESTAMP(si.posting_date, si.posting_time) BETWEEN %(start)s AND %(end)s",
		"NOT " + _fully_returned_sql("si"),
		# An addition belongs to its order, unless the order itself is gone
		f"""(IFNULL(si.custom_parent_order, '') = '' OR EXISTS (
			SELECT 1 FROM `tabSales Invoice` pp
			WHERE pp.name = si.custom_parent_order AND (pp.docstatus = 2 OR {_fully_returned_sql("pp")})
		))""",
	]
	params = {"from_date": start.date(), "to_date": end.date(), "start": start, "end": end}
	if not is_call_center:
		conditions.append("si.branch = %(branch)s")
		params["branch"] = branch or "___NONE___"

	select = f"""SELECT {ALL_ORDERS_FIELDS}
		FROM `tabSales Invoice` si
			LEFT JOIN `tabCustomer` cust ON cust.name = si.customer
			LEFT JOIN `tabKDS Order` ko ON ko.sales_invoice = si.name"""
	orders = frappe.db.sql(
		f"""{select} WHERE {" AND ".join(conditions)}
		ORDER BY si.posting_date DESC, si.posting_time DESC, si.creation DESC""",
		params,
		as_dict=True,
	)
	if not orders:
		return {"date": str(day), "rows": []}

	additions = frappe.db.sql(
		f"""{select}
		WHERE si.docstatus = 1 AND IFNULL(si.is_return, 0) = 0
			AND si.posting_date >= %(from_date)s AND si.custom_parent_order IN %(names)s
			AND si.name NOT IN %(names)s AND NOT {_fully_returned_sql("si")}
		ORDER BY si.posting_date, si.posting_time, si.creation""",
		{"from_date": params["from_date"], "names": tuple(o.name for o in orders)},
		as_dict=True,
	)
	additions_of = {}
	for a in additions:
		additions_of.setdefault(a.custom_parent_order, []).append(a)

	# The kitchen ticket and the delivery are the order's, even for an addition left on its own
	owners = {o.name: [o.name] + ([o.custom_parent_order] if o.custom_parent_order else []) for o in orders}
	references = list({name for names in owners.values() for name in names})
	drivers = _delivered(references)
	open_tickets = set(
		frappe.get_all(
			"KDS Order",
			filters={"sales_invoice": ["in", references], "status": ["not in", ["Completed", "Cancelled", "Returned"]]},
			pluck="sales_invoice",
		)
	)

	finished = []
	for o in orders:
		chain = [o] + additions_of.get(o.name, [])
		if any(flt(inv.outstanding_amount) > 0.01 for inv in chain):
			continue
		if o.custom_order_type in DELIVERY_TYPES:
			if not any(name in drivers for name in owners[o.name]):
				continue
		elif any(name in open_tickets for name in owners[o.name]):
			continue
		finished.append(o)

	rows = [inv for o in finished for inv in [o] + additions_of.get(o.name, [])]
	enriched = {inv.name: inv for inv in _enrich_all_orders(rows)} if rows else {}
	out = []
	for o in finished:
		row = enriched[o.name]
		row.supplements = [enriched[a.name] for a in additions_of.get(o.name, [])]
		row.driver_name = next((drivers[name] for name in owners[o.name] if drivers.get(name)), None)
		out.append(row)
	return {"date": str(day), "rows": out}


def _delivered(references):
	"""{invoice: driver name} for the orders handed to the customer (no name for Talabat's driver)."""
	rows = frappe.get_all(
		"Delivery Assignment",
		filters={
			"order_doctype": "Sales Invoice",
			"order_reference": ["in", references],
			"status": "Delivered",
			"docstatus": ["!=", 2],
		},
		fields=["order_reference", "driver"],
	)
	ids = list({r.driver for r in rows if r.driver})
	names = (
		{d.name: d.full_name for d in frappe.get_all("Driver", filters={"name": ["in", ids]}, fields=["name", "full_name"])}
		if ids
		else {}
	)
	return {r.order_reference: names.get(r.driver) for r in rows}


def _day_window(target_date=None):
	"""(day, start, end) of a business day of the user's POS Profile; a calendar day without one."""
	from ecs_posnext.api.business_day import business_day_range

	profile = frappe.db.get_value(
		"POS Opening Shift",
		{"user": frappe.session.user, "status": "Open", "docstatus": 1},
		"pos_profile",
		order_by="creation desc",
	)
	day = getdate(target_date) if target_date else None
	if profile:
		window = business_day_range(profile, day)
		if window:
			start, end = (get_datetime(w) for w in window)
			return day or start.date(), start, end
		shift = frappe.db.get_value(
			"POS Profile", profile, ["custom_shift_start_time", "custom_shift_end_time"], as_dict=True
		)
		opens = get_time(shift.custom_shift_start_time) if shift and shift.custom_shift_start_time else None
		closes = get_time(shift.custom_shift_end_time) if shift and shift.custom_shift_end_time else None
		if opens and closes and opens != closes:
			now = now_datetime()
			if not day:
				# Before opening time it is still yesterday's day
				day = now.date() if now.time() >= opens else now.date() - timedelta(days=1)
			end_day = day if opens < closes else day + timedelta(days=1)
			return day, datetime.combine(day, opens), datetime.combine(end_day, closes)
	day = day or now_datetime().date()
	return day, datetime.combine(day, datetime.min.time()), datetime.combine(day, datetime.max.time())
