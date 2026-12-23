# Copyright (c) 2026, ECS and contributors
# For license information, please see license.txt
"""Additions returned from the same screen as their order.

The return screen shows an order and its additions as one list. Each invoice still gets its
own return (its own refund, stock and entries), but they are submitted in one request: the
first one through submit_invoice, the others from here, before it answers. An error in any of
them undoes them all.
"""

import frappe
from frappe import _

from ecs_posnext.api.order_chain import order_chain_root


def submit_addition_returns(main_return, rows, data):
	"""Submit the other returns of the request. Returns their names."""
	from ecs_posnext.api.invoices import submit_invoice

	root = order_chain_root(main_return.return_against)
	seen = {main_return.return_against}
	# The approval given for the first return covers the ones prepared with it
	approved = frappe.flags.get("call_center_return_approved")
	covers_all = bool(approved) and approved == main_return.return_against
	names = []
	try:
		for row in rows:
			row = frappe.parse_json(row) or {}
			invoice = frappe.parse_json(row.get("invoice")) or {}
			target = invoice.get("return_against")
			if not invoice.get("is_return") or not target or target in seen or order_chain_root(target) != root:
				frappe.throw(_("The prepared return does not belong to order {0}.").format(root))
			seen.add(target)
			if covers_all:
				frappe.flags.call_center_return_approved = target
			result = submit_invoice(
				invoice=invoice,
				data={
					"return_handling": row.get("return_handling"),
					"return_source": data.get("return_source"),
					"branch_approved": data.get("branch_approved"),
					"cancelled_by_manager": data.get("cancelled_by_manager"),
				},
			)
			names.append(result["name"])
	finally:
		frappe.flags.call_center_return_approved = approved
	return names
