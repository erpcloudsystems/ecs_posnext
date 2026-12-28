"""One way to do each thing: the screens that do what another screen already does are stopped.

Each one is a POS Stopped Screen record, so it can be opened again from the Desk by unticking
"Stopped". A stopped screen leaves the menus and takes no new records. What was recorded on it
stays, and can still be opened, corrected and cancelled.
"""

import json

import frappe
from frappe import _

# DocType: (what to use instead, why). The records are made from this table once; after that the
# record is the only thing read.
STOPPABLE = {
	"POS Opening Shift": (
		"Pos Super Opening",
		"Branch shifts are prepared in Pos Super Opening and started from the POS. This stops new shifts from the Desk form only.",
	),
	"POS Closing Shift": ("POS Cashier Shift Closing", "Cashier shifts are closed in POS Cashier Shift Closing."),
	"POS Super Closing": ("POS Business Day", "The day is closed from POS Business Day."),
	"POS Shift Group Closing": ("POS Business Day", "The day is closed from POS Business Day."),
	"Dispatch Shift": ("Dispatcher", "The Dispatcher works on the POS shift of its user."),
}
# Screens another app may replace. They are stopped only when that app calls stop_screens() for them,
# so a site without the replacement keeps them.
REPLACEABLE = ("Blind Inventory Count", "POS Cash Transfer", "POS Branch Expense")
PAGES = {
	"POS Super Closing": ("pos_super_closing",),
	"POS Branch Expense": ("pos-branch-expenses",),
}
WORKSPACE = "POSNext"


def get_stopped():
	"""{doctype: what to use instead} of the screens stopped now."""
	if not frappe.db.exists("DocType", "POS Stopped Screen"):
		return {}
	rows = frappe.get_all(
		"POS Stopped Screen", filters={"stopped": 1}, fields=["reference_doctype", "use_instead"]
	)
	return {row.reference_doctype: row.use_instead for row in rows}


def is_stopped(doctype):
	return bool(
		frappe.db.exists("DocType", "POS Stopped Screen")
		and frappe.db.get_value("POS Stopped Screen", doctype, "stopped")
	)


def stop_screens(screens):
	"""Stop each {doctype: (what to use instead, why)}. A record that is there already is kept as it is,
	so a screen opened again from the Desk stays open."""
	for doctype, (use_instead, reason) in screens.items():
		if not frappe.db.exists("DocType", doctype) or frappe.db.exists("POS Stopped Screen", doctype):
			continue
		frappe.get_doc(
			{
				"doctype": "POS Stopped Screen",
				"reference_doctype": doctype,
				"stopped": 1,
				"use_instead": use_instead,
				"reason": reason,
			}
		).insert(ignore_permissions=True)


def refuse_if_stopped(doctype):
	"""For the calls that do the work of a stopped screen without making its record."""
	if is_stopped(doctype):
		frappe.throw(
			_("{0} is stopped. Please use {1} instead.").format(
				_(doctype), _(frappe.db.get_value("POS Stopped Screen", doctype, "use_instead"))
			),
			title=_("Screen Stopped"),
		)


def stopped_targets():
	"""The DocTypes and pages the menus leave out."""
	stopped = get_stopped()
	return set(stopped) | {page for doctype in stopped for page in PAGES.get(doctype, ())}


def block_new_record(doc, method=None):
	"""before_insert of every DocType in STOPPABLE and REPLACEABLE."""
	# The POS and Pos Super Opening set the flag. An amended record corrects an old one.
	if doc.flags.from_pos or doc.get("amended_from") or frappe.flags.in_migrate or frappe.flags.in_patch:
		return
	refuse_if_stopped(doc.doctype)


def add_to_boot(bootinfo):
	"""The Desk hides its New buttons for a DocType the user cannot create, and the side menu
	leaves the stopped screens out."""
	stopped = get_stopped()
	bootinfo.pos_stopped_screens = stopped
	can_create = (bootinfo.get("user") or {}).get("can_create")
	if can_create:
		bootinfo["user"]["can_create"] = [doctype for doctype in can_create if doctype not in stopped]
	targets = stopped_targets()
	for sidebar in (bootinfo.get("module_sidebars") or {}).values():
		if sidebar.get("items"):
			sidebar["items"] = [row for row in sidebar["items"] if row.get("link_to") not in targets]


def update_workspace(doctype, stopped):
	"""Take one screen off the POSNext workspace, or put it back. Nothing else on it is touched."""
	if not frappe.db.exists("Workspace", WORKSPACE):
		return
	from ecs_posnext.patches.rebuild_posnext_workspace import SECTIONS, _block, _shortcut

	targets = {doctype, *PAGES.get(doctype, ())}
	ws = frappe.get_doc("Workspace", WORKSPACE)
	if ws.get("standard") and not frappe.conf.developer_mode:
		return  # the Desk refuses the edit; the page itself still says it is stopped
	blocks = json.loads(ws.content or "[]")
	present = [row for row in ws.shortcuts if row.link_to in targets]
	if stopped:
		if not present:
			return
		labels = {row.label for row in present}
		ws.set("shortcuts", [row for row in ws.shortcuts if row not in present])
		blocks = [b for b in blocks if b.get("data", {}).get("shortcut_name") not in labels]
	else:
		there = {row.link_to for row in present}
		for section, rows in SECTIONS:
			for label, kind, target in rows:
				if target in targets and target not in there:
					ws.append("shortcuts", _shortcut(label, kind, target))
					block = _block("shortcut", {"shortcut_name": label, "col": 3})
					blocks.insert(_end_of_section(blocks, section), block)
	ws.content = json.dumps(blocks)
	ws.flags.ignore_permissions = True
	ws.save()


def _end_of_section(blocks, section):
	inside = False
	for at, block in enumerate(blocks):
		if block.get("type") == "header":
			if inside:
				return at
			inside = f">{section}<" in block.get("data", {}).get("text", "")
		elif inside and block.get("type") == "spacer":
			return at
	return len(blocks)
