# Copyright (c) 2025, BrainWise and contributors
# For license information, please see license.txt

"""
Sales Invoice Override
Handles wallet payments that require party information for Receivable accounts.

"""

import frappe
from frappe.utils import cint, flt, cstr
from erpnext.accounts.doctype.sales_invoice.sales_invoice import SalesInvoice
from erpnext.accounts.utils import get_account_currency

from ecs_posnext.pos_next.doctype.pos_accounting_settings.pos_accounting_settings import records_cost

def _get_post_change_gl_entries_setting():
	"""
	Get post_change_gl_entries setting compatible with ERPNext v15 and v16.

	- ERPNext v15: Field is in 'Accounts Settings'
	- ERPNext v16: Field moved to ERPNext's 'POS Settings' (singleton)

	Since ecs_posnext has its own 'POS Settings' doctype (non-singleton) that overrides
	ERPNext's, we read directly from the Singles table for v16 compatibility.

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
	def set_pos_fields(self, for_validate=False):
		"""Keep the payment amounts the cashier actually entered.

		ERPNext 15.124 changed `update_multi_mode_option()` to clear the payments
		table on every `set_missing_values()` call made without `for_validate`, and
		refill it from the POS Profile with rows that carry no amount. The POS builds
		the invoice from the cashier's payload and then calls `set_missing_values()`,
		so those amounts were wiped, `calculate_paid_amount()` summed zeros, and every
		POS invoice came out Unpaid.

		`set_pos_fields` is the only path that reaches `update_multi_mode_option` for a
		Sales Invoice, so restoring here covers every caller rather than one call site.

		The rows are put back only when ERPNext actually dropped them: if it leaves
		amounts in place (an older build, or a different code path) its result stands,
		and an invoice that arrives with no payments at all — a draft save — is left
		alone so the profile's default modes are still filled in as before.
		"""
		incoming = [
			{
				"mode_of_payment": row.mode_of_payment,
				"amount": flt(row.amount),
				"base_amount": flt(row.base_amount),
				"account": row.account,
				"type": row.type,
				"default": row.default,
			}
			for row in (self.get("payments") or [])
		]

		# ERPNext v16 raises a "Payment methods refreshed" toast whenever it refills the
		# payments table. It lands in _server_messages ahead of any real error, and the POS
		# showed it instead of the validation error that failed the submit. The POS has its
		# own payment dialog, so drop that toast.
		logged = len(frappe.local.message_log)
		pos = super().set_pos_fields(for_validate)
		refreshed_msg = frappe._("Payment methods refreshed. Please review before proceeding.")
		frappe.local.message_log = frappe.local.message_log[:logged] + [
			m
			for m in frappe.local.message_log[logged:]
			if not (m.get("alert") and m.get("message") == refreshed_msg)
		]

		# Nothing was paid on the way in — nothing to protect.
		if not any(row["amount"] for row in incoming):
			return pos

		# ERPNext kept the amounts — leave its result untouched.
		if any(flt(row.amount) for row in (self.get("payments") or [])):
			return pos

		self.set("payments", [])
		for row in incoming:
			self.append("payments", row)

		return pos

	def update_packing_list(self):
		pass
	
	def get_item_list(self):
		il = []
		# for d in self.get("items"):
			# if d.qty is None:
				# frappe.throw(_("Row {0}: Qty is mandatory").format(d.idx))
			# frappe.throw(f"{il}")
		for p in self.get("packed_items"):
			if check_item_maintains_stock(p.item_code):
				# if p.parent_detail_docname == d.name and p.parent_item == d.item_code:
					# the packing details table's qty is already multiplied with parent's qty
					
				il.append(
					frappe._dict(
						{
							"warehouse": p.warehouse or  self.get("items")[0].warehouse,
							"item_code": p.item_code,
							"qty": flt(p.qty),
							"uom": p.uom,
							"batch_no": cstr(p.batch_no).strip(),
							"serial_no": cstr(p.serial_no).strip(),
							"name": p.name,
							"target_warehouse": p.target_warehouse,
							"company": self.company,
							"voucher_type": self.doctype,
							"allow_zero_valuation": 1,
							# "sales_invoice_item": d.get("sales_invoice_item"),
							# "dn_detail": d.get("dn_detail"),
							"incoming_rate": p.get("incoming_rate"),
							"item_row": p,
						}
					)
				)
		return self._one_row_per_item(il)

	@staticmethod
	def _one_row_per_item(rows):
		"""An ingredient or a bag that several items of the order share leaves the stock in one movement.

		With two movements of one item in one voucher, ERPNext queues a Repost Item Valuation to redo its
		value in the background: thousands a day, for orders that change nothing in the past."""
		merged = {}
		for i, row in enumerate(rows):
			tracked = row.batch_no or row.serial_no
			key = i if tracked else (row.item_code, row.warehouse, row.target_warehouse)
			first = merged.get(key)
			if not first:
				merged[key] = row
				continue
			qty = first.qty + row.qty
			if qty:
				first.incoming_rate = (
					flt(first.incoming_rate) * first.qty + flt(row.incoming_rate) * row.qty
				) / qty
			first.qty = qty
			first.uom = frappe.get_cached_value("Item", first.item_code, "stock_uom")
		return list(merged.values())

	def get_voucher_details(self, default_expense_account, default_cost_center, sle_map):
		"""The rows whose stock is written to the accounts.

		The stock of an order leaves by its packed rows (get_item_list), and ERPNext looks for it by
		the sold rows, finds none and records no cost. The packed rows are given here with the account
		and the cost center of the item they were sold in. POS Accounting Settings says from when.
		"""
		rows = super().get_voucher_details(default_expense_account, default_cost_center, sle_map)
		packed = self.get("packed_items")
		if not packed or not records_cost(self.posting_date):
			return rows

		from ecs_posnext.api.invoices import PACKAGING_ROW_PREFIX

		by_row_id = {i.get("posa_row_id"): i for i in self.items if i.get("posa_row_id")}
		by_item = {}
		for item in self.items:
			by_item.setdefault(item.item_code, item)

		details = list(rows)
		for p in packed:
			row_id = cstr(p.get("posa_row_id")).removeprefix(PACKAGING_ROW_PREFIX)
			sold_in = by_row_id.get(row_id) or by_item.get(p.parent_item) or self.items[0]
			details.append(
				frappe._dict(
					name=p.name,
					idx=sold_in.idx,
					doctype=sold_in.doctype,
					item_code=p.item_code,
					expense_account=self._cost_account(sold_in),
					cost_center=sold_in.cost_center
					or self.cost_center
					or frappe.get_cached_value("Company", self.company, "cost_center"),
					project=sold_in.get("project"),
				)
			)
		return details

	def _cost_account(self, item):
		account = item.get("expense_account")
		if account and frappe.get_cached_value("Account", account, "report_type") == "Profit and Loss":
			return account
		return frappe.get_cached_value("Company", self.company, "default_expense_account")

	def make_pos_gl_entries(self, gl_entries):
		"""
		Override to add party information for wallet payment accounts.

		The standard ERPNext implementation doesn't set party_type/party for
		payment mode accounts, which causes validation errors for Receivable
		accounts (like wallet accounts).
		"""
		if cint(self.is_pos):
			skip_change_gl_entries = not _get_post_change_gl_entries_setting()

			for payment_mode in self.payments:
				if skip_change_gl_entries and payment_mode.account == self.account_for_change_amount:
					payment_mode.base_amount -= flt(self.change_amount)

				if payment_mode.amount:
					# POS, make payment entries
					# Credit entry to debit_to (customer receivable)
					gl_entries.append(
						self.get_gl_dict(
							{
								"account": self.debit_to,
								"party_type": "Customer",
								"party": self.customer,
								"against": payment_mode.account,
								"credit": payment_mode.base_amount,
								"credit_in_account_currency": payment_mode.base_amount
								if self.party_account_currency == self.company_currency
								else payment_mode.amount,
								# Same rule as ERPNext and as the return's own Debtors entry: a refund
								# books against the original only when the return settles there
								# (update_outstanding_for_self off). Booking it there while the credit
								# sat on the return left the original "Partly Paid" with a false debt.
								"against_voucher": self.return_against
								if cint(self.is_return) and self.return_against and not cint(self.get("update_outstanding_for_self"))
								else self.name,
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
								"debit": payment_mode.base_amount,
								"debit_in_account_currency": payment_mode.base_amount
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


def check_item_maintains_stock(item_code):
	maintain_stock = frappe.get_cached_doc("Item", item_code).is_stock_item
	return bool(maintain_stock)
