"""A shift closing shows what the system expects only after Submit. The drafts saved before that rule
still hold the figures, so they are emptied: the count stays, and Submit works the figures out."""

import frappe

from ecs_posnext.pos_next.doctype.pos_cashier_shift_closing.pos_cashier_shift_closing import (
	FIGURE_TABLES,
	FIGURES,
)


def execute():
	doctype = "POS Cashier Shift Closing"
	meta = frappe.get_meta(doctype)
	for draft in frappe.get_all(doctype, filters={"docstatus": 0}, fields=["name", "cash_counted"]):
		values = dict.fromkeys(FIGURES, 0)
		values.update(
			approved_by=None,
			approval_datetime=None,
			status="Counted" if draft.cash_counted else "Awaiting Count",
		)
		frappe.db.set_value(doctype, draft.name, values, update_modified=False)
		for table in FIGURE_TABLES:
			frappe.db.delete(
				meta.get_field(table).options, {"parent": draft.name, "parenttype": doctype, "parentfield": table}
			)
