# -*- coding: utf-8 -*-
# Copyright (c) 2026, ECS and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class POSShiftCashDeclaration(Document):
	"""Cash a cashier declares in the drawer when signing out of an open shift.
	The next cashier confirms (or corrects) it when taking the shift over."""
