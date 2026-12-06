# Copyright (c) 2026, ECS and contributors
"""Charged-to-employee returns: link each existing Journal Entry and its return both ways.

The entry (header and every account row) gets "Return Invoice" = the return, and the return
gets "Employee Charge Journal Entry" = the entry when it has none. The entries are found by
their reference (cheque_no = the return) and their Employee party row. Idempotent.
Runs before fixtures are synced, so it creates the fields it writes to (same definitions as
the fixtures, which then keep them up to date).
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	_ensure_fields()

	rows = frappe.db.sql(
		"""SELECT DISTINCT je.name AS je, si.name AS ret
		FROM `tabJournal Entry` je
		JOIN `tabJournal Entry Account` jea ON jea.parent = je.name AND jea.party_type = 'Employee'
		JOIN `tabSales Invoice` si ON si.name = je.cheque_no AND si.is_return = 1
		WHERE je.docstatus = 1
		ORDER BY je.creation""",
		as_dict=True,
	)
	for r in rows:
		frappe.db.set_value("Journal Entry", r.je, "custom_return_invoice", r.ret, update_modified=False)
		frappe.db.sql(
			"UPDATE `tabJournal Entry Account` SET custom_return_invoice = %s WHERE parent = %s",
			(r.ret, r.je),
		)
		if not frappe.db.get_value("Sales Invoice", r.ret, "custom_employee_charge_journal_entry"):
			frappe.db.set_value(
				"Sales Invoice", r.ret, "custom_employee_charge_journal_entry", r.je, update_modified=False
			)
	frappe.db.commit()


def _ensure_fields():
	link = {"fieldtype": "Link", "options": "Sales Invoice", "read_only": 1, "no_copy": 1,
		"label": "Return Invoice", "depends_on": "eval:doc.custom_return_invoice"}
	fields = {}
	if not frappe.get_meta("Journal Entry").has_field("custom_return_invoice"):
		fields["Journal Entry"] = [dict(link, fieldname="custom_return_invoice", insert_after="cheque_date")]
	if not frappe.get_meta("Journal Entry Account").has_field("custom_return_invoice"):
		fields["Journal Entry Account"] = [dict(link, fieldname="custom_return_invoice", insert_after="reference_name")]
	if not frappe.get_meta("Sales Invoice").has_field("custom_employee_charge_journal_entry"):
		fields["Sales Invoice"] = [{
			"fieldname": "custom_employee_charge_journal_entry", "fieldtype": "Link",
			"options": "Journal Entry", "label": "Employee Charge Journal Entry",
			"insert_after": "return_against", "read_only": 1, "no_copy": 1,
			"depends_on": "eval:doc.custom_employee_charge_journal_entry",
		}]
	if fields:
		create_custom_fields(fields, update=False)
