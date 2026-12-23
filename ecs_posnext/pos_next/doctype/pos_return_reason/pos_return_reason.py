# Copyright (c) 2026, ECS and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class POSReturnReason(Document):
	def validate(self):
		self.reason = " ".join((self.reason or "").split())
