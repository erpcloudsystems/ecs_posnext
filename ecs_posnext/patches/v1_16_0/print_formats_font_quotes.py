"""
Report print formats print with their own layout again.

print_formats_local_fonts wrote the font names in single quotes. Report print
formats are JS templates and the template engine fails on those quotes, so the
POS printed the plain table instead. See ecs_posnext.print_assets.
"""

import frappe

from ecs_posnext.print_assets import FONTS_PATH, requote_font_faces


def execute():
	changed = False
	for pf in frappe.get_all(
		"Print Format",
		filters={"print_format_type": "JS"},
		or_filters=[["html", "like", f"%{FONTS_PATH}%"], ["css", "like", f"%{FONTS_PATH}%"]],
		fields=["name", "html", "css"],
	):
		values = {}
		for field in ("html", "css"):
			new = requote_font_faces(pf.get(field))
			if new != pf.get(field):
				values[field] = new
		if values:
			frappe.db.set_value("Print Format", pf.name, values, update_modified=False)
			changed = True

	if changed:
		frappe.clear_cache(doctype="Print Format")
