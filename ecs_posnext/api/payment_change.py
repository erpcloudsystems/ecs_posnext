# Copyright (c) 2026, ECS and contributors
# For license information, please see license.txt
"""Change the payment method of an already paid order (All Orders -> Change Payment Method).

A paid order's money sits in one of two places, and both are corrected where they are:
  - paid inside the POS invoice: its payment rows. The amount moves to the row of the new
    method, and the invoice's own ledger gets Dr new account / Cr old account;
  - collected later (Pay Outstanding / driver collection): a Payment Entry. It is cancelled
    and booked again under the new method, on the same shift and date.
The closing of the shift, the refund of a return, the View window and every report read those
rows and entries, so they all follow. (A separate Journal Entry was used before: the accounts
were right, but the cashier was still expected to count the old method.)
Sales, stock and the total paid are not touched. Who changed it, who approved it, from what to
what and the receipt number are kept on the invoice's timeline and in POS Audit Log.
"""

import frappe
from frappe import _
from frappe.utils import flt

from ecs_posnext.api.sales_invoice_hooks import (
	is_payment_mode_allowed_for_order_type,
	sync_payment_type,
	throw_if_mode_not_allowed,
)

_TOLERANCE = 0.01


def _mode_account(mode_of_payment, company):
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import get_bank_cash_account

	if not frappe.db.exists("Mode of Payment", mode_of_payment):
		frappe.throw(_("Invalid mode of payment: {0}").format(mode_of_payment))
	account = get_bank_cash_account(mode_of_payment, company).get("account")
	if not account:
		frappe.throw(
			_("No account is set for mode of payment {0} in company {1}.").format(mode_of_payment, company)
		)
	return account


def _assert_open_period(invoice):
	"""A closed cashier shift / business day is counted already: nothing may move in it."""
	shift = invoice.get("custom_pos_cashier_shift")
	business_day = invoice.get("custom_pos_business_day")
	shift_closed = shift and frappe.db.get_value("POS Cashier Shift", shift, "status") == "Closed"
	day_closed = business_day and frappe.db.get_value("POS Business Day", business_day, "status") == "Closed"
	if shift_closed or day_closed:
		frappe.throw(
			_(
				"Order {0} belongs to a closed cashier shift / business day, so its payment method "
				"cannot be changed."
			).format(invoice.name),
			title=_("Closed Period Locked"),
		)
	# Money collected later belongs to the shift that collected it
	from ecs_posnext.api.cashier_shift import is_opening_shift_open

	for pe in _collections(invoice.name):
		if (
			pe.reference_no
			and frappe.db.exists("POS Opening Shift", pe.reference_no)
			and not is_opening_shift_open(pe.reference_no)
		):
			frappe.throw(
				_("Order {0} was collected on a shift that is already counted, so its payment method cannot be changed.").format(
					invoice.name
				),
				title=_("Closed Period Locked"),
			)


def _collections(invoice_name):
	"""Money received on the invoice by Payment Entries, one row per entry."""
	return frappe.db.sql(
		"""select pe.name, pe.mode_of_payment, pe.reference_no, sum(ref.allocated_amount) as amount
		from `tabPayment Entry Reference` ref
		join `tabPayment Entry` pe on pe.name = ref.parent
		where ref.reference_doctype = 'Sales Invoice' and ref.reference_name = %s
			and pe.docstatus = 1 and pe.party_type = 'Customer' and pe.payment_type = 'Receive'
		group by pe.name order by pe.creation""",
		invoice_name,
		as_dict=True,
	)


def get_paid_by_mode(invoice):
	"""{mode_of_payment: amount} actually received on the invoice (net of change and refunds)."""
	paid = {}
	rows = [r for r in (invoice.get("payments") or []) if flt(r.amount) > 0 and r.mode_of_payment]
	for r in rows:
		paid[r.mode_of_payment] = paid.get(r.mode_of_payment, 0) + flt(r.amount)
	change = flt(invoice.get("change_amount"))
	if change > 0 and paid:
		# change given back comes out of the cash taken (largest cash-like row, else largest)
		from ecs_posnext.api.cashier_shift import _is_cash_mode

		cash = [m for m in paid if _is_cash_mode(m)] or list(paid)
		target = max(cash, key=lambda m: paid[m])
		paid[target] = max(paid[target] - change, 0)

	pes = frappe.db.sql(
		"""select pe.mode_of_payment, pe.payment_type, ref.allocated_amount
		from `tabPayment Entry Reference` ref
		join `tabPayment Entry` pe on pe.name = ref.parent
		where ref.reference_doctype = 'Sales Invoice' and ref.reference_name = %s
			and pe.docstatus = 1 and pe.party_type = 'Customer'""",
		invoice.name,
		as_dict=True,
	)
	for pe in pes:
		if not pe.mode_of_payment:
			continue
		sign = 1 if pe.payment_type == "Receive" else -1
		paid[pe.mode_of_payment] = paid.get(pe.mode_of_payment, 0) + sign * flt(pe.allocated_amount)
	return {m: flt(a, 2) for m, a in paid.items() if abs(flt(a)) > 0.0001}


def _check_invoice(invoice_name):
	invoice = frappe.get_doc("Sales Invoice", invoice_name)
	frappe.has_permission("Sales Invoice", "read", doc=invoice, throw=True)
	if invoice.docstatus != 1 or invoice.is_return:
		frappe.throw(_("Only a submitted order can have its payment method changed."))
	if flt(invoice.outstanding_amount) > _TOLERANCE:
		frappe.throw(_("Order {0} is not fully paid. Use Pay Outstanding first.").format(invoice.name))
	if frappe.db.exists("Sales Invoice", {"return_against": invoice.name, "docstatus": 1, "is_return": 1}):
		frappe.throw(_("Order {0} has a return. Its payment method cannot be changed.").format(invoice.name))
	_assert_open_period(invoice)
	return invoice


def _receipt_modes(modes):
	"""The methods that need a receipt number (Mode of Payment > Required Receipt)."""
	if not modes or not frappe.db.has_column("Mode of Payment", "custom_required_receipt"):
		return []
	return frappe.get_all(
		"Mode of Payment", filters={"name": ["in", list(modes)], "custom_required_receipt": 1}, pluck="name"
	)


@frappe.whitelist()
def get_change_payment_method_preview(invoice_name):
	"""Current payment split + the modes the new method may be picked from."""
	invoice = _check_invoice(invoice_name)
	paid = get_paid_by_mode(invoice)
	modes = []
	if invoice.get("pos_profile"):
		modes = frappe.get_all(
			"POS Payment Method", filters={"parent": invoice.pos_profile}, pluck="mode_of_payment", order_by="idx"
		)
	for m in paid:
		if m not in modes:
			modes.append(m)
	modes = [m for m in modes if is_payment_mode_allowed_for_order_type(m, invoice.get("custom_order_type"))]
	return {
		"paid": [{"mode_of_payment": m, "amount": a} for m, a in paid.items()],
		"total_paid": flt(sum(paid.values()), 2),
		"modes": modes,
		"receipt_modes": _receipt_modes(modes),
		"order_type": invoice.get("custom_order_type"),
		"currency": invoice.currency,
	}


@frappe.whitelist()
def change_payment_method(invoice_name, payments, approved_by=None, receipt_number=None):
	"""Re-book the money received on a paid order under the given modes.

	`payments` is a JSON list of {mode_of_payment, amount} whose total equals what the order
	received.
	"""
	from ecs_posnext.api.manager_approval import approved_manager

	approved_by = approved_manager(approved_by, required=True, order=invoice_name)
	payments = frappe.parse_json(payments) if isinstance(payments, str) else payments
	receipt_number = (receipt_number or "").strip()
	# Two screens on the same order wait for each other: the second one sees the new method
	frappe.db.get_value("Sales Invoice", invoice_name, "name", for_update=True)
	invoice = _check_invoice(invoice_name)

	new = {}
	for p in payments or []:
		mode, amount = (p.get("mode_of_payment") or "").strip(), flt(p.get("amount"), 2)
		if not mode or amount <= 0:
			continue
		throw_if_mode_not_allowed(mode, invoice.get("custom_order_type"), invoice.name)
		new[mode] = flt(new.get(mode, 0) + amount, 2)
	if not new:
		frappe.throw(_("Choose at least one payment method."))

	old = get_paid_by_mode(invoice)
	total_old, total_new = flt(sum(old.values()), 2), flt(sum(new.values()), 2)
	if abs(total_old - total_new) > _TOLERANCE:
		frappe.throw(
			_("The new payments total {0} but the order received {1}. They must match.").format(total_new, total_old)
		)

	delta = {m: flt(new.get(m, 0) - old.get(m, 0), 2) for m in {**old, **new}}
	delta = {m: d for m, d in delta.items() if abs(d) >= _TOLERANCE}
	if not delta:
		frappe.throw(_("The payment method is the same as the current one. Nothing to change."))
	if _receipt_modes([m for m, d in delta.items() if d > 0]) and not receipt_number:
		frappe.throw(_("Receipt Number is mandatory"))

	on_invoice, on_entries = _split_change(invoice, delta)
	if on_invoice:
		_correct_invoice_payments(invoice, on_invoice)
	for entry, change in on_entries.items():
		_rebook_collection(entry, invoice.name, change)

	old_receipt = invoice.get("custom_receipt_number") or ""
	if invoice.meta.has_field("custom_receipt_number"):
		# One number is kept per order: that of the method it is paid with now
		keep = receipt_number or (old_receipt if _receipt_modes(new) else "")
		if keep != old_receipt:
			frappe.db.set_value("Sales Invoice", invoice.name, "custom_receipt_number", keep, update_modified=False)

	# Order's payment type follows the largest new method (Version row = who / when / old -> new)
	sync_payment_type(invoice.name, max(new, key=lambda m: new[m]), source=None)
	_record(invoice, old, new, old_receipt, receipt_number, approved_by)
	return {
		"status": "success",
		"payment_type": frappe.db.get_value("Sales Invoice", invoice.name, "custom_payment_type"),
	}


def _split_change(invoice, delta):
	"""Where each move happens: ({mode: +/-} on the invoice's rows, {Payment Entry: {...}}).

	What leaves a method is taken from the invoice's own rows first, then from its collections;
	what a new method receives goes to the place it was taken from."""
	own = {}
	for row in invoice.get("payments") or []:
		if flt(row.amount) > 0 and row.mode_of_payment:
			own[row.mode_of_payment] = own.get(row.mode_of_payment, 0) + flt(row.amount)
	entries = _collections(invoice.name)
	freed = []  # [place, amount]: place None is the invoice itself
	changes = {}

	def add(place, mode, amount):
		change = changes.setdefault(place, {})
		change[mode] = flt(change.get(mode, 0) + amount, 2)

	for mode, amount in delta.items():
		left = -amount
		if left <= 0:
			continue
		places = [(None, own.get(mode, 0))] + [(e.name, e.amount) for e in entries if e.mode_of_payment == mode]
		for place, has in places:
			take = flt(min(left, flt(has)), 2)
			if take <= 0:
				continue
			add(place, mode, -take)
			freed.append([place, take])
			left = flt(left - take, 2)
		if left >= _TOLERANCE:
			frappe.throw(_("The amount paid with {0} was not found. Refresh the page and try again.").format(mode))
	for mode, amount in delta.items():
		left = amount
		while left > 0 and freed:
			place, has = freed[0]
			take = flt(min(left, has), 2)
			add(place, mode, take)
			left, freed[0][1] = flt(left - take, 2), flt(has - take, 2)
			if freed[0][1] <= 0:
				freed.pop(0)
	return changes.pop(None, None), changes


def _correct_invoice_payments(invoice, change):
	"""Move the amounts between the payment rows of a submitted invoice, and in its ledger.

	Cash given back as change stays on the cash row: a customer who gave 200 for an order of
	135 leaves 65 there, which the change of 65 brings to nothing, here as in the closing."""
	from erpnext.accounts.general_ledger import make_gl_entries

	rate = flt(invoice.conversion_rate) or 1
	gl = []
	for mode, amount in change.items():
		account = _mode_account(mode, invoice.company)
		rows = [r for r in invoice.payments if r.mode_of_payment == mode]
		if amount > 0:
			row = rows[0] if rows else invoice.append(
				"payments",
				{
					"mode_of_payment": mode,
					"account": account,
					"type": frappe.db.get_value("Mode of Payment", mode, "type"),
					"amount": 0,
				},
			)
			account = row.account or account
			row.amount = flt(flt(row.amount) + amount, 2)
			row.base_amount = flt(row.amount * rate, 2)
			if row.is_new() or not row.name:
				row.docstatus = invoice.docstatus
				row.db_insert()
			else:
				row.db_update()
			gl.append((account, amount))
			continue
		left = -amount
		for row in rows:
			take = flt(min(left, flt(row.amount)), 2)
			if take <= 0:
				continue
			row.amount = flt(row.amount - take, 2)
			row.base_amount = flt(row.amount * rate, 2)
			if row.amount:
				row.db_update()
			else:
				frappe.db.delete("Sales Invoice Payment", {"name": row.name})
			gl.append((row.account or account, -take))
			left = flt(left - take, 2)

	per_account = {}
	for account, amount in gl:
		per_account[account] = flt(per_account.get(account, 0) + amount, 2)
	entries = [
		invoice.get_gl_dict(
			{
				"account": account,
				"against": invoice.customer,
				"debit": flt(max(amount, 0) * rate, 2),
				"credit": flt(max(-amount, 0) * rate, 2),
				"debit_in_account_currency": flt(max(amount, 0) * rate, 2),
				"credit_in_account_currency": flt(max(-amount, 0) * rate, 2),
				"cost_center": invoice.get("cost_center"),
				"remarks": _("Payment method change of order {0}").format(invoice.name),
			},
			item=invoice,
		)
		for account, amount in per_account.items()
		if amount
	]
	if entries:  # two methods may share one account
		make_gl_entries(entries, merge_entries=False, update_outstanding="No")


def _rebook_collection(entry_name, invoice_name, change):
	"""Cancel a collection and book it again: what stays under its method, and one entry for
	each new method. The other orders it paid keep their part."""
	from ecs_posnext.ecs_posnext.api.dispatcher import _booked_by_system, _save_collection, _stamp_pos_links

	entry = frappe.get_doc("Payment Entry", entry_name)
	collected_by = entry.owner
	moved = -sum(a for a in change.values() if a < 0)
	with _booked_by_system():
		entry.flags.ignore_permissions = True
		entry.cancel()

	def book(mode, amount, references):
		pe = frappe.copy_doc(entry)
		pe.amended_from = None
		pe.docstatus = 0
		pe.posting_date = entry.posting_date
		pe.reference_no, pe.reference_date = entry.reference_no, entry.reference_date
		pe.mode_of_payment = mode
		if mode != entry.mode_of_payment:
			pe.paid_to = _mode_account(mode, entry.company)
			pe.paid_to_account_type = None
		pe.paid_amount = pe.received_amount = amount
		pe.set("references", [])
		for ref in references:
			pe.append("references", ref)
		pe.custom_remarks = 1
		pe.remarks = _("Payment method change of {0}: was {1} on {2}").format(
			invoice_name, entry.mode_of_payment, entry.name
		)
		_stamp_pos_links(pe, pe.reference_no)
		_save_collection(pe)
		# Still the collection of whoever took the money, not of whoever corrected it
		frappe.db.set_value("Payment Entry", pe.name, "owner", collected_by, update_modified=False)

	rest, left = [], moved
	for ref in entry.references:
		amount = flt(ref.allocated_amount)
		if ref.reference_doctype == "Sales Invoice" and ref.reference_name == invoice_name:
			take = min(left, amount)
			amount, left = flt(amount - take, 2), flt(left - take, 2)
		if amount > 0:
			rest.append(
				{
					"reference_doctype": ref.reference_doctype,
					"reference_name": ref.reference_name,
					"allocated_amount": amount,
				}
			)
	remaining = flt(flt(entry.paid_amount) - moved, 2)
	if remaining >= _TOLERANCE:
		book(entry.mode_of_payment, remaining, rest)
	for mode, amount in change.items():
		if amount > 0:
			book(
				mode,
				amount,
				[{"reference_doctype": "Sales Invoice", "reference_name": invoice_name, "allocated_amount": amount}],
			)


def _record(invoice, old, new, old_receipt, receipt_number, approved_by):
	from ecs_posnext.api.business_day import log_pos_event

	def text(paid, receipt):
		methods = ", ".join(f"{m} {a}" for m, a in paid.items())
		return f"{methods} ({_('Receipt Number')} {receipt})" if receipt else methods

	before, after = text(old, old_receipt), text(new, receipt_number)
	invoice.add_comment(
		"Info",
		_("Payment method changed by {0}{1}: {2} -> {3}.").format(
			frappe.session.user, f" (approved by {approved_by})" if approved_by else "", before, after
		),
	)
	log_pos_event(
		action="Override",
		reference_doctype="Sales Invoice",
		reference_name=invoice.name,
		pos_profile=invoice.get("pos_profile"),
		pos_business_day=invoice.get("custom_pos_business_day"),
		old_value=before,
		new_value=after,
		reason=_("Payment method change") + (f" ({approved_by})" if approved_by else ""),
	)
