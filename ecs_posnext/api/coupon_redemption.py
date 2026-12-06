# Copyright (c) 2026, ECS and contributors
# For license information, please see license.txt
"""POS Coupon use, recorded when a Sales Invoice is submitted — by any path.

The coupon applied at checkout is saved on the invoice (posa_coupons row, see
invoices._prepare_invoice_doc). On submit this module, for each coupon on the invoice:
  - records a POS Coupon Redemption (every use — a Call Center draft approved later by
    the branch included),
  - counts the use and, for an amount coupon, takes what was spent off its balance
    (an order smaller than the coupon leaves the rest for the same customer),
  - for a compensation coupon, posts the compensation Journal Entry:
        Dr Customer Compensation expense   (cost center of the complaint's branch)
        Cr the account the invoice's discount reduced (additional discount account,
           else the income account its items post to)   — the discount part
        Cr the delivery charge's shipping account          — a waived delivery fee
A full return (or a cancellation) of that order gives the coupon back: the use is
uncounted, the amount goes back to the balance, the Redemption is marked returned and
the compensation entry is cancelled.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, now_datetime, nowdate

from ecs_posnext.pos_next.doctype.pos_coupon.pos_coupon import coupon_balance


# ---------------------------------------------------------------------------
# Hooks (Sales Invoice)
# ---------------------------------------------------------------------------
def on_submit(doc, method=None):
	if doc.get("is_return"):
		if doc.get("return_against") and _fully_returned(doc.return_against):
			_give_back(doc.return_against, return_invoice=doc.name)
		return
	for row in doc.get("posa_coupons") or []:
		if row.get("coupon"):
			_redeem(doc, row.coupon)


def on_cancel(doc, method=None):
	if not doc.get("is_return"):
		_give_back(doc.name, return_invoice=None)


# ---------------------------------------------------------------------------
# Redeem
# ---------------------------------------------------------------------------
def _redeem(invoice, coupon_name):
	if frappe.db.exists("POS Coupon Redemption", {"coupon": coupon_name, "invoice_name": invoice.name}):
		return  # already recorded (re-submitted / replayed)
	coupon = frappe.get_doc("POS Coupon", coupon_name)

	given = flt(invoice.get("discount_amount"))
	balance = coupon_balance(coupon)
	if balance is not None:
		given = min(given, balance)  # never more than was left on the coupon

	redemption = frappe.get_doc({
		"doctype": "POS Coupon Redemption",
		"coupon": coupon.name,
		"coupon_code": coupon.coupon_code,
		"customer": invoice.customer,
		"customer_name": invoice.get("customer_name"),
		"invoice_doctype": invoice.doctype,
		"invoice_name": invoice.name,
		"redeemed_on": now_datetime(),
		"discount_type": coupon.discount_type,
		"discount_percentage": coupon.discount_percentage,
		"discount_amount": given,
	})
	redemption.insert(ignore_permissions=True)

	values = {"used": cint(coupon.used) + 1, "last_used_on": now_datetime()}
	if balance is not None:
		values["balance"] = max(flt(balance - given, coupon.precision("discount_amount")), 0)
	frappe.db.set_value("POS Coupon", coupon.name, values, update_modified=False)

	from ecs_posnext.pos_next.doctype.pos_coupon.pos_coupon import _mark_complaint_coupon_redeemed
	_mark_complaint_coupon_redeemed(coupon.name)

	je = _post_compensation_entry(invoice, coupon, redemption, given)
	if je:
		redemption.db_set("journal_entry", je, update_modified=False)


def _post_compensation_entry(invoice, coupon, redemption, given):
	"""The compensation as an expense of the branch that caused the complaint.

	Only for coupons minted by a Compensation Coupon Request. A missing setting never
	blocks the sale: it is logged (Error Log "Compensation JE – Missing Config") and the
	redemption is still recorded.
	"""
	request = frappe.db.get_value(
		"Compensation Coupon Request", {"pos_coupon": coupon.name},
		["name", "branch", "complaint", "complaint_number"], as_dict=True,
	)
	if not request:
		return None
	fee_waived = flt(invoice.get("custom_compensation_fee_waived"))
	if given <= 0 and fee_waived <= 0:
		return None

	branch = request.branch or invoice.get("branch")
	expense_account = _compensation_expense_account(branch, invoice)
	if not expense_account:
		frappe.log_error(
			title="Compensation JE – Missing Config",
			message="Set 'Compensation Expense Account' in POS Settings (Customer Compensation Accounts). "
			f"No compensation entry for coupon {coupon.coupon_code} on invoice {invoice.name}.",
		)
		return None

	discount_account = invoice.get("additional_discount_account") or next(
		(i.income_account for i in invoice.items if i.get("income_account")), None
	)
	fee_account = (
		frappe.db.get_value("Delivery Charges", invoice.get("posa_delivery_charges"), "shipping_account")
		if fee_waived and invoice.get("posa_delivery_charges") else None
	)
	if fee_waived and not fee_account:
		fee_account = discount_account
	cost_center = _branch_cost_center(branch, invoice.company) or invoice.get("cost_center")

	je = frappe.new_doc("Journal Entry")
	je.voucher_type = "Journal Entry"
	je.company = invoice.company
	je.posting_date = nowdate()
	je.cheque_no = invoice.name
	je.cheque_date = nowdate()
	je.user_remark = _("Customer compensation: coupon {0} used on {1} — complaint {2}").format(
		coupon.coupon_code, invoice.name, request.complaint_number or request.complaint or "-"
	)
	if branch and je.meta.has_field("branch"):
		je.branch = branch
	je.append("accounts", {
		"account": expense_account,
		"debit_in_account_currency": given + fee_waived,
		"cost_center": cost_center,
	})
	if given > 0:
		je.append("accounts", {
			"account": discount_account,
			"credit_in_account_currency": given,
			"cost_center": cost_center,
		})
	if fee_waived > 0:
		je.append("accounts", {
			"account": fee_account,
			"credit_in_account_currency": fee_waived,
			"cost_center": cost_center,
		})
	je.flags.ignore_permissions = True
	je.insert()
	je.submit()
	return je.name


def _compensation_expense_account(branch, invoice):
	"""POS Settings → Compensation Expense Account: the complaint branch's POS profile
	first, then the invoice's profile, then any POS Settings that sets it."""
	profiles = []
	if branch:
		profiles += frappe.get_all(
			"POS Profile", filters={"branch": branch, "company": invoice.company, "disabled": 0}, pluck="name"
		)
	if invoice.get("pos_profile"):
		profiles.append(invoice.pos_profile)
	for profile in profiles:
		if frappe.db.exists("POS Settings", profile):
			account = frappe.db.get_value("POS Settings", profile, "compensation_expense_account")
			if account:
				return account
	return frappe.db.get_value("POS Settings", {"compensation_expense_account": ["is", "set"]}, "compensation_expense_account")


def _branch_cost_center(branch, company):
	if not branch:
		return None
	return (
		frappe.db.get_value("POS Profile", {"branch": branch, "company": company, "disabled": 0}, "cost_center")
		or frappe.db.get_value("Cost Center", {"branch": branch, "company": company}, "name")
		or frappe.db.get_value("Cost Center", {"cost_center_name": branch, "company": company}, "name")
	)


# ---------------------------------------------------------------------------
# Give back (full return / cancel)
# ---------------------------------------------------------------------------
def _fully_returned(invoice_name):
	"""Every line of the order has been returned (by this and earlier returns)."""
	sold = frappe.db.sql(
		"select ifnull(sum(qty), 0) from `tabSales Invoice Item` where parent = %s", invoice_name
	)[0][0]
	returned = frappe.db.sql(
		"""select ifnull(sum(abs(i.qty)), 0) from `tabSales Invoice Item` i
		join `tabSales Invoice` r on r.name = i.parent
		where r.return_against = %s and r.is_return = 1 and r.docstatus = 1""",
		invoice_name,
	)[0][0]
	return flt(sold) > 0 and flt(returned) >= flt(sold) - 0.0001


def _give_back(invoice_name, return_invoice=None):
	redemptions = frappe.get_all(
		"POS Coupon Redemption",
		filters={"invoice_name": invoice_name, "returned": 0},
		fields=["name", "coupon", "discount_amount", "journal_entry"],
	)
	for red in redemptions:
		coupon = frappe.db.get_value(
			"POS Coupon", red.coupon, ["name", "used", "discount_type", "discount_amount", "balance"], as_dict=True
		)
		if coupon:
			values = {"used": max(cint(coupon.used) - 1, 0)}
			if coupon_balance(coupon) is not None:
				values["balance"] = min(flt(coupon.balance) + flt(red.discount_amount), flt(coupon.discount_amount))
			frappe.db.set_value("POS Coupon", coupon.name, values, update_modified=False)
		frappe.db.set_value(
			"POS Coupon Redemption", red.name,
			{"returned": 1, "return_invoice": return_invoice, "returned_on": now_datetime()},
			update_modified=False,
		)
		if red.journal_entry and frappe.db.get_value("Journal Entry", red.journal_entry, "docstatus") == 1:
			je = frappe.get_doc("Journal Entry", red.journal_entry)
			je.flags.ignore_permissions = True
			je.cancel()
