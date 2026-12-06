# -*- coding: utf-8 -*-
# Copyright (c) 2026, ECS and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class POSShiftHandover(Document):
	"""One row per handover of an open POS Opening Shift between cashiers.

	The shift's current cashier is the to_user of its latest handover (or the
	opening user when it has none). See ecs_posnext.api.shifts.
	"""
