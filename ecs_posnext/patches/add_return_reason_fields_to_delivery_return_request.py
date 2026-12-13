# Copyright (c) 2026, ECS and contributors
"""Add reason type / details / return handling fields to 'Delivery Return Request' (idempotent)."""

import frappe

FIELDS = [
	{"fieldname": "reason_type", "label": "Reason Type", "fieldtype": "Data",
	 "description": "نوع سبب المرتجع المختار من القائمة", "insert_after": "reason"},
	{"fieldname": "reason_details", "label": "Reason Details", "fieldtype": "Small Text",
	 "description": "توضيح سبب المرتجع كما كتبه الفرع", "insert_after": "reason_type"},
	{"fieldname": "return_handling", "label": "Return Handling", "fieldtype": "Select",
	 "options": "\nstock\nwastage",
	 "description": "اختيار الفرع: رجوع للمخزون أو هالك، يُطبَّق تلقائيًا عند الموافقة",
	 "insert_after": "reason_details"},
]


def execute():
	if not frappe.db.exists("DocType", "Delivery Return Request"):
		return
	doc = frappe.get_doc("DocType", "Delivery Return Request")
	existing = {f.fieldname for f in doc.fields}
	changed = False
	for f in FIELDS:
		if f["fieldname"] in existing:
			continue
		spec = {k: v for k, v in f.items() if k != "insert_after"}
		idx = next((i for i, x in enumerate(doc.fields) if x.fieldname == f["insert_after"]), len(doc.fields) - 1)
		doc.append("fields", spec)
		row = doc.fields.pop()
		doc.fields.insert(idx + 1, row)
		existing.add(f["fieldname"])
		changed = True
	if changed:
		for i, row in enumerate(doc.fields, 1):
			row.idx = i
		doc.save(ignore_permissions=True)
		frappe.db.commit()
