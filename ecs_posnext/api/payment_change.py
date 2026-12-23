# Copyright (c) 2026, ECS and contributors
# For license information, please see license.txt
"""Change the payment method of an already paid order (All Orders -> Change Payment Method).

How a paid order's money sits in the books:
  - paid inside the POS invoice (is_pos payments rows): the invoice's own GL posts
    Dr <mode's account> / Cr Debtors - the rows of a submitted invoice cannot be edited;
  - collected later (Pay Outstanding / driver collection): a Payment Entry per mode,
    Dr <mode's account> / Cr Debtors, allocated to the invoice.
The money received is therefore "per mode account". Changing the method moves it between
those accounts with ONE Journal Entry (Dr new mode's account / Cr old mode's account), so
the invoice stays paid, no Payment Entry is cancelled and no stock / sales posting is
touched. The entry is linked to the invoice (cheque_no + a comment on the invoice) and the
order's payment type follows the new method (Version row kept, like a collection does).
"""

import frappe
from frappe import _
from frappe.utils import flt, nowdate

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
		"order_type": invoice.get("custom_order_type"),
		"currency": invoice.currency,
	}


@frappe.whitelist()
def change_payment_method(invoice_name, payments, approved_by=None):
	"""Re-book the money received on a paid order under the given modes.

	`payments` is a JSON list of {mode_of_payment, amount} whose total equals what the order
	received. Posts one Journal Entry moving the difference between the modes' accounts.
	"""
	from ecs_posnext.api.manager_approval import approved_manager

	approved_by = approved_manager(approved_by, required=True)
	payments = frappe.parse_json(payments) if isinstance(payments, str) else payments
	invoice = _check_invoice(invoice_name)

	new = {}
	for p in payments or []:
		mode, amount = (p.get("mode_of_payment") or "").strip(), flt(p.get("amount"))
		if not mode or amount <= 0:
			continue
		throw_if_mode_not_allowed(mode, invoice.get("custom_order_type"), invoice.name)
		new[mode] = new.get(mode, 0) + amount
	if not new:
		frappe.throw(_("Choose at least one payment method."))

	old = get_paid_by_mode(invoice)
	total_old, total_new = flt(sum(old.values()), 2), flt(sum(new.values()), 2)
	if abs(total_old - total_new) > _TOLERANCE:
		frappe.throw(
			_("The new payments total {0} but the order received {1}. They must match.").format(total_new, total_old)
		)

	# net movement per account: + = money moves in (debit), - = money moves out (credit)
	delta = {}
	for mode in set(old) | set(new):
		diff = flt(new.get(mode, 0)) - flt(old.get(mode, 0))
		if abs(diff) > _TOLERANCE / 10:
			acc = _mode_account(mode, invoice.company)
			delta[acc] = delta.get(acc, 0) + diff
	delta = {a: flt(d, 2) for a, d in delta.items() if abs(flt(d, 2)) > 0}
	if not delta:
		frappe.throw(_("The payment method is the same as the current one. Nothing to change."))

	je = frappe.new_doc("Journal Entry")
	je.voucher_type = "Journal Entry"
	je.company = invoice.company
	je.posting_date = nowdate()
	je.cheque_no = invoice.name
	je.cheque_date = nowdate()
	je.user_remark = _("Payment method change of order {0}: {1} -> {2} (by {3}{4})").format(
		invoice.name,
		", ".join(f"{m} {a}" for m, a in old.items()),
		", ".join(f"{m} {a}" for m, a in new.items()),
		frappe.session.user,
		f", approved by {approved_by}" if approved_by else "",
	)
	if invoice.get("branch") and je.meta.has_field("branch"):
		je.branch = invoice.branch
	for account, diff in delta.items():
		row = {"account": account, "cost_center": invoice.get("cost_center")}
		row["debit_in_account_currency" if diff > 0 else "credit_in_account_currency"] = abs(diff)
		if invoice.get("branch"):
			row["branch"] = invoice.branch
		je.append("accounts", row)
	je.flags.ignore_permissions = True
	je.insert()
	je.submit()

	# Order's payment type follows the largest new method (Version row = who / when / old -> new)
	top = max(new, key=lambda m: new[m])
	sync_payment_type(invoice.name, top, source=None)
	invoice.add_comment(
		"Info",
		_("Payment method changed by {0}{1}: {2} -> {3}. Journal Entry {4}.").format(
			frappe.session.user,
			f" (approved by {approved_by})" if approved_by else "",
			", ".join(f"{m} {a}" for m, a in old.items()),
			", ".join(f"{m} {a}" for m, a in new.items()),
			je.name,
		),
	)
	return {"status": "success", "journal_entry": je.name, "payment_type": invoice.reload().get("custom_payment_type")}
