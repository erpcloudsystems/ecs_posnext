# Copyright (c) 2025, BrainWise and contributors
# For license information, please see license.txt

"""
Sales Invoice Override
Handles wallet payments that require party information for Receivable accounts.

"""

import frappe
from frappe import _
from frappe.utils import cint, flt
from erpnext.accounts.doctype.pricing_rule.utils import get_applied_pricing_rules
from erpnext.accounts.doctype.sales_invoice.sales_invoice import SalesInvoice, get_total_in_party_account_currency
from erpnext.accounts.utils import get_account_currency

def _get_post_change_gl_entries_setting():
	"""
	Get post_change_gl_entries setting compatible with ERPNext v15 and v16.

	- ERPNext v15: Field is in 'Accounts Settings'
	- ERPNext v16: Field moved to ERPNext's 'POS Settings' (singleton)

	Since ecs_posnext used to ship a clashing "POS Settings" doctype (now "POS Next Settings"),
	we read ERPNext's Singles table directly for v16 compatibility.

	Returns:
		int: 1 if post_change_gl_entries is enabled, 0 otherwise (default: 0)
	"""
	# Check if field exists in Accounts Settings schema (v15)
	meta = frappe.get_meta("Accounts Settings")
	if meta.has_field("post_change_gl_entries"):
		value = frappe.db.get_single_value("Accounts Settings", "post_change_gl_entries")
		return cint(value) if value is not None else 0

	# For v16, read directly from Singles table using Query Builder to avoid ORM issues
	# ERPNext's POS Settings is a singleton, data stored in Singles table
	Singles = frappe.qb.DocType("Singles")
	result = (
		frappe.qb.from_(Singles)
		.select(Singles.value)
		.where(Singles.doctype == "POS Settings")
		.where(Singles.field == "post_change_gl_entries")
		.limit(1)
		.run()
	)
	return cint(result[0][0]) if result else 0

class CustomSalesInvoice(SalesInvoice):
	"""
	Custom Sales Invoice class that handles wallet payments correctly.

	When a wallet payment is made using a Receivable account, ERPNext requires
	party information in the GL entry. This override adds party_type and party
	for wallet payment methods marked with is_wallet_payment.
	"""

	def set_missing_item_details(self, for_validate=False):
		"""
		Clear an empty pricing_rules ("[]") before ERPNext re-checks it.

		For an item that only matches rules it doesn't qualify for (e.g. the
		coupon-based "Pricing Rule for nachos"), ERPNext stores pricing_rules
		as the string "[]". On validate that string is truthy, so ERPNext calls
		remove_pricing_rule_for_item(), which resets discount_percentage and
		rate - wiping a manual item discount given in the POS (e.g.
		SINV-26-335398 saved Nachos at 18 instead of the discounted rate).
		"""
		if cint(self.is_pos):
			for item in self.get("items"):
				if item.get("pricing_rules") and not get_applied_pricing_rules(item.pricing_rules):
					item.pricing_rules = ""
		super().set_missing_item_details(for_validate=for_validate)

	def counts_coupon_use(self):
		"""
		Keep POS Coupons out of ERPNext's native "Coupon Code" handling.

		The POS stores a "POS Coupon" code in coupon_code and validates/counts it
		itself. ERPNext v16 also looks the code up in "Coupon Code" on validate,
		submit and cancel, which fails with "Coupon Code ... not found".
		"""
		if self.coupon_code and frappe.db.exists("POS Coupon", {"coupon_code": self.coupon_code}):
			return False
		return super().counts_coupon_use()

	def get_invalid_links(self, is_submittable=False, prefetched=None):
		"""
		Accept a POS Coupon code in coupon_code.

		coupon_code is a Link to ERPNext's "Coupon Code", but the POS stores a
		"POS Coupon" code there (see counts_coupon_use). Without this, an invoice
		carrying such a code fails to save with "Could not find Coupon Code".
		"""
		# Frappe clears a link it cannot find, so read the code before it runs.
		coupon_code = self.get("coupon_code")
		invalid_links, cancelled_links = super().get_invalid_links(
			is_submittable=is_submittable, prefetched=prefetched
		)
		if coupon_code and frappe.db.exists("POS Coupon", {"coupon_code": coupon_code}):
			invalid_links = [link for link in invalid_links if link[0] != "coupon_code"]
			self.coupon_code = coupon_code
		return invalid_links, cancelled_links

	def before_submit(self):
		super().before_submit()
		self.validate_not_partly_paid()

	def validate_not_partly_paid(self):
		"""Block submitting an invoice that would come out "Partly Paid" (same rule as set_status)."""
		if cint(self.is_return):
			return

		outstanding_amount = flt(self.outstanding_amount, self.precision("outstanding_amount"))
		total = get_total_in_party_account_currency(self)
		if 0 < outstanding_amount < total:
			frappe.throw(
				_("Partial payment is not allowed. Paid {0} of {1}, outstanding {2}. Please pay the full amount.").format(
					frappe.format_value(total - outstanding_amount, currency=self.currency),
					frappe.format_value(total, currency=self.currency),
					frappe.format_value(outstanding_amount, currency=self.currency),
				),
				title=_("Partly Paid Invoice"),
			)

	def make_item_gl_entries(self, gl_entries, deferred_return_items=None):
		"""
		Book POS Offer (Give Product) free items at their offer's rate_give_item.

		ecs_vim's CustomSalesInvoice implements this split (free item's income
		account gets rate_give_item net of VAT, deducted from the qualifying item),
		but this class replaces ecs_vim's in override_doctype_class, so delegate to
		it for invoices carrying POS Offer free lines.
		"""
		if (
			any(cint(item.get("posa_is_offer")) for item in self.get("items"))
			and self.get("posa_offers")
			and "ecs_vim" in frappe.get_installed_apps()
		):
			from ecs_vim.doctype_triggers.accounting.sales_invoice.override_sales_invoice import (
				CustomSalesInvoice as VimSalesInvoice,
			)

			return VimSalesInvoice.make_item_gl_entries(self, gl_entries, deferred_return_items)

		return super().make_item_gl_entries(gl_entries, deferred_return_items)

	def make_pos_gl_entries(self, gl_entries):
		"""
		Override to add party information for wallet payment accounts.

		The standard ERPNext implementation doesn't set party_type/party for
		payment mode accounts, which causes validation errors for Receivable
		accounts (like wallet accounts).
		"""
		if cint(self.is_pos):
			skip_change_gl_entries = not _get_post_change_gl_entries_setting()

			change_by_row = self.get_change_by_payment_row() if skip_change_gl_entries else {}

			for payment_mode in self.payments:
				base_amount = flt(
					flt(payment_mode.base_amount) - change_by_row.get(payment_mode.idx, 0),
					payment_mode.precision("base_amount"),
				)
				if base_amount:
					against_voucher = self.name
					if self.is_return and self.return_against and not self.update_outstanding_for_self:
						against_voucher = self.return_against

					# POS, make payment entries
					# Credit entry to debit_to (customer receivable)
					gl_entries.append(
						self.get_gl_dict(
							{
								"account": self.debit_to,
								"party_type": "Customer",
								"party": self.customer,
								"against": payment_mode.account,
								"credit": base_amount,
								"credit_in_account_currency": base_amount
								if self.party_account_currency == self.company_currency
								else payment_mode.amount,
								"against_voucher": against_voucher,
								"against_voucher_type": self.doctype,
								"cost_center": self.cost_center,
							},
							self.party_account_currency,
							item=self,
						)
					)

					# Debit entry to payment mode account
					payment_mode_account_currency = get_account_currency(payment_mode.account)

					# Get party info for wallet payments
					party_type, party = self.get_party_and_party_type_for_pos_gl_entry(
						payment_mode.mode_of_payment, payment_mode.account
					)

					gl_entries.append(
						self.get_gl_dict(
							{
								"account": payment_mode.account,
								"party_type": party_type,
								"party": party,
								"against": self.customer,
								"debit": base_amount,
								"debit_in_account_currency": base_amount
								if payment_mode_account_currency == self.company_currency
								else payment_mode.amount,
								"cost_center": self.cost_center,
							},
							payment_mode_account_currency,
							item=self,
						)
					)

			if not skip_change_gl_entries:
				if hasattr(self, "get_gle_for_change_amount"):
					# ERPNext v16+: Method renamed and returns a list of GL entries
					# that needs to be extended to the main gl_entries list
					gl_entries.extend(self.get_gle_for_change_amount())
				else:
					# ERPNext v15: Method takes gl_entries as parameter
					# and appends change amount entries directly to it
					self.make_gle_for_change_amount(gl_entries)

	def get_change_by_payment_row(self):
		"""
		Split the change over the payment rows, cash first: {row idx: change to take out}.

		ERPNext takes the full change out of every row on the change account, and writes
		it back on the row. When Loyalty shares that account with Cash (SINV-26-44733:
		cash 12 + loyalty 12 on a 12 invoice), or the entries are built twice, the change
		was deducted twice and the invoice stayed unpaid. The rows are left untouched here.
		"""
		change = flt(self.base_change_amount)
		rows = [p for p in self.payments if p.account == self.account_for_change_amount]
		change_by_row = {}
		for row in sorted(rows, key=lambda p: p.type != "Cash"):
			if change <= 0:
				break
			cut = min(change, max(flt(row.base_amount), 0))
			change_by_row[row.idx] = cut
			change = flt(change - cut, self.precision("base_change_amount"))
		return change_by_row

	def get_party_and_party_type_for_pos_gl_entry(self, mode_of_payment, account):
		"""
		Get party type and party for wallet payment GL entries.

		For wallet payments (Mode of Payment with is_wallet_payment=1),
		returns Customer as party_type and the invoice customer as party.
		For regular payments, returns empty strings.
		"""
		is_wallet_mode_of_payment = frappe.db.get_value(
			"Mode of Payment", mode_of_payment, "is_wallet_payment"
		)

		party_type, party = "", ""
		if is_wallet_mode_of_payment:
			party_type, party = "Customer", self.customer

		return party_type, party
