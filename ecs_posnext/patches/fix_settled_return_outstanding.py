# Copyright (c) 2026, ECS and contributors
"""Returns settled on their original invoice: show the ledger's (zero) balance.

A POS return posted with update_outstanding_for_self off books its credit and refund
against the original invoice, yet its own outstanding_amount kept grand total − paid
(e.g. −100 when the original was unpaid). Reset it to what the Payment Ledger actually
holds against the return — 0 unless something was later booked against it.
"""

import frappe
from frappe.utils import flt


def execute():
	rows = frappe.db.sql(
		"""
		SELECT r.name, r.outstanding_amount,
			IFNULL((SELECT SUM(p.amount_in_account_currency) FROM `tabPayment Ledger Entry` p
				WHERE p.against_voucher_type = 'Sales Invoice' AND p.against_voucher_no = r.name
				AND p.delinked = 0), 0) AS ledger
		FROM `tabSales Invoice` r
		WHERE r.is_return = 1 AND r.docstatus = 1 AND r.update_outstanding_for_self = 0
			AND IFNULL(r.return_against, '') != '' AND ABS(r.outstanding_amount) > 0.005
		""",
		as_dict=True,
	)
	for r in rows:
		if abs(flt(r.ledger) - flt(r.outstanding_amount)) > 0.005:
			frappe.db.set_value("Sales Invoice", r.name, "outstanding_amount", flt(r.ledger), update_modified=False)
	frappe.db.commit()
