import frappe
import json
from frappe import _
from frappe.utils import now_datetime, add_to_date, flt, get_datetime, cint, time_diff_in_seconds

from ecs_posnext.api.branch_scope import assert_kitchen_branch, kitchen_branch_filter, kitchen_branches

DEFAULT_RETURN_GRACE_MINUTES = 2


def get_return_grace_minutes(branch=None):
	"""Minutes after an order reaches the KDS during which it may be returned freely.
	Read from the branch KDS Settings, then the default record, else the fallback."""
	val = None
	if branch:
		val = frappe.db.get_value("KDS Settings", {"branch": branch}, "return_grace_minutes")
	if val is None:
		val = frappe.db.get_value("KDS Settings", {"is_default": 1}, "return_grace_minutes")
	val = cint(val)
	return val if val > 0 else DEFAULT_RETURN_GRACE_MINUTES


def _return_setting(fieldname):
	"""Read one POS Return Settings field straight from tabSingles.

	Deliberately NOT frappe.db.get_single_value: that goes through get_meta (which raises
	on a site that has not migrated the doctype yet) and casts a missing Check field to 0
	— indistinguishable from an admin switching the feature off. Reading the row directly
	keeps "never configured" (None) apart from "explicitly disabled" (0), so an existing
	site keeps the approval route until someone actually turns it off."""
	try:
		row = frappe.db.sql(
			"SELECT `value` FROM `tabSingles` WHERE `doctype` = %s AND `field` = %s",
			("POS Return Settings", fieldname),
		)
	except Exception:
		return None
	return row[0][0] if row else None


def is_branch_return_approval_enabled():
	"""System-wide switch for the past-grace Branch Return Approval route (POS Return
	Settings). Defaults to ON so an un-migrated site keeps the existing behaviour."""
	val = _return_setting("enable_branch_return_approval")
	if val is None:
		return True
	return bool(cint(val))


def get_past_grace_block_message(elapsed_min, grace):
	"""Message shown when the approval route is off and a past-grace return is refused."""
	custom = (_return_setting("past_grace_block_message") or "").strip()
	if custom:
		return custom
	return _(
		"This order reached the kitchen {0} min ago (grace {1} min) and can no longer be "
		"returned. Branch return approvals are disabled for this system."
	).format(elapsed_min, grace)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_item_ingredients(item_code):
    """Return ingredient list from Product Bundle, falling back to template if variant."""
    if not item_code:
        return []

    def _bundle_ingredients(code):
        bundle = frappe.db.get_value("Product Bundle", {"new_item_code": code}, "name")
        if not bundle:
            return []
        items = frappe.get_all(
            "Product Bundle Item",
            filters={"parent": bundle},
            fields=["item_code", "qty", "description", "custom_is_fixed"],
        )
        for i in items:
            i["item_name"] = frappe.db.get_value("Item", i.item_code, "item_name") or i.item_code
        return items

    ingredients = _bundle_ingredients(item_code)
    if not ingredients:
        variant_of = frappe.db.get_value("Item", item_code, "variant_of")
        if variant_of:
            ingredients = _bundle_ingredients(variant_of)
    return ingredients


def _get_item_kds_station(item_code):
    """Return kds_station for an item, falling back to its variant template if not set."""
    if not item_code:
        return ""
    station = frappe.db.get_value("Item", item_code, "kds_station") or ""
    if not station:
        variant_of = frappe.db.get_value("Item", item_code, "variant_of")
        if variant_of:
            station = frappe.db.get_value("Item", variant_of, "kds_station") or ""
    return station


# Used when an order type has no target of its own. Mirrors
# FALLBACK_TARGET_MINUTES in the KDS Settings doctype controller.
FALLBACK_TARGET_MINUTES = 15

_SETTINGS_FIELDS = [
    "warning_threshold_pct",
    "pickup_target_minutes", "delivery_target_minutes",
    "dine_in_target_minutes", "talabat_target_minutes",
    "alarm_on_return", "alarm_seconds", "restart_timer_on_addition", "show_finished_items",
]


def _get_settings_for_branch(branch):
    """Return KDS Settings for the given branch, falling back to the default record."""
    settings = None
    if branch:
        settings = frappe.db.get_value(
            "KDS Settings", {"branch": branch}, _SETTINGS_FIELDS, as_dict=True,
        )
    if not settings:
        settings = frappe.db.get_value(
            "KDS Settings", {"is_default": 1}, _SETTINGS_FIELDS, as_dict=True,
        )
    return settings or {
        "warning_threshold_pct": 70,
        "pickup_target_minutes": 0, "delivery_target_minutes": 0,
        "dine_in_target_minutes": 0, "talabat_target_minutes": 0,
        "alarm_on_return": 1, "alarm_seconds": 30,
        "restart_timer_on_addition": 1, "show_finished_items": 1,
    }


def _get_target_minutes(settings, order_type):
    """Pick the per-order-type target, falling back to FALLBACK_TARGET_MINUTES."""
    mapping = {
        "Pickup":   "pickup_target_minutes",
        "Delivery": "delivery_target_minutes",
        "Dine In":  "dine_in_target_minutes",
        "Talabat":  "talabat_target_minutes",
    }
    field = mapping.get(order_type or "")
    if field:
        val = settings.get(field) or 0
        if val > 0:
            return val
    return FALLBACK_TARGET_MINUTES


# ---------------------------------------------------------------------------
# Sales Invoice on_submit hook — creates KDS Order
# ---------------------------------------------------------------------------

def assert_return_within_grace(original_name, branch_approved=False):
	"""Guard: a return is free only within the branch's grace window after the order hit
	the KDS. Past that, prepared food is likely wasted, so a branch manager must approve.
	No KDS ticket (kitchen never involved) or already within grace → allowed.

	The approval route itself is switchable system-wide from POS Return Settings. With it
	off, a past-grace return has no approval path at all and is refused outright — the
	error carries no RETURN_NEEDS_BRANCH_APPROVAL marker, so the POS shows it as a plain
	refusal instead of routing the payload to Need My Action."""
	if branch_approved:
		return
	ko = frappe.db.get_value(
		"KDS Order", {"sales_invoice": original_name},
		["order_time", "branch", "status"], as_dict=True,
	)
	if not ko or not ko.order_time:
		return  # kitchen never made a ticket — nothing to waste
	grace = get_return_grace_minutes(ko.branch)
	elapsed_min = time_diff_in_seconds(now_datetime(), ko.order_time) / 60.0
	if elapsed_min <= grace:
		return

	if not is_branch_return_approval_enabled():
		frappe.throw(
			get_past_grace_block_message(int(elapsed_min), grace),
			title=_("Return Not Allowed"),
		)

	frappe.throw(
		_("RETURN_NEEDS_BRANCH_APPROVAL: This order reached the kitchen {0} min ago "
		  "(grace {1} min). A branch manager must approve the return.").format(
			int(elapsed_min), grace
		),
		title=_("Branch Approval Required"),
	)


def _notify_kds_reversal(action, invoice_name, source=None, reason=None, items=None, on_board=True):
    """Push a visible KDS alert when an order is returned / cancelled, so the kitchen
    stops preparing it. `invoice_name` is the ORIGINAL order (the one the kitchen knows).
    `on_board` is False once the kitchen has finished the order: nothing is left to stop."""
    info = frappe.db.get_value(
        "Sales Invoice", invoice_name,
        ["custom_number_order", "branch", "pos_profile"], as_dict=True,
    ) or {}
    frappe.publish_realtime(
        "kds_update",
        {
            "action": action,
            "invoice": invoice_name,
            "number": info.get("custom_number_order"),
            "branch": info.get("branch"),
            "is_call_center": "call center" in (info.get("pos_profile") or "").lower(),
            "returned_source": source,
            "return_reason": reason,
            "returned_items": items,
            "on_board": bool(on_board),
        },
        after_commit=True,
    )


def _returned_items_if_partial(return_doc, force=False):
    """The cancelled items (as text lines) when this return does NOT take the whole order,
    otherwise None. Compared by quantity against the original order's lines."""
    original = return_doc.get("return_against")
    original_qty = flt(frappe.db.sql(
        "SELECT IFNULL(SUM(qty), 0) FROM `tabSales Invoice Item` WHERE parent = %s", (original,)
    )[0][0])
    earlier = flt(frappe.db.sql(
        "SELECT IFNULL(SUM(ABS(sii.qty)), 0) FROM `tabSales Invoice Item` sii "
        "JOIN `tabSales Invoice` si ON si.name = sii.parent "
        "WHERE si.return_against = %s AND si.is_return = 1 AND si.docstatus = 1 AND si.name != %s",
        (original, return_doc.name),
    )[0][0])
    rows = [r for r in (return_doc.get("items") or []) if flt(r.get("qty"))]
    now_qty = sum(abs(flt(r.get("qty"))) for r in rows)
    if not force and earlier + now_qty >= original_qty - 0.001:
        return None
    lines = []
    for r in rows:
        qty = abs(flt(r.get("qty")))
        qty_text = str(int(qty)) if qty == int(qty) else str(qty)
        flavor = _return_row_flavor(r)
        name_text = r.get("item_name") or r.get("item_code")
        if flavor:
            name_text = "{0} ({1})".format(name_text, flavor)
        lines.append("{0} x{1}".format(name_text, qty_text))
    return lines


def _return_row_flavor(row):
    """The picked options (e.g. the flavor) of the ORIGINAL line this return row reverses."""
    src = row.get("sales_invoice_item")
    raw = frappe.db.get_value("Sales Invoice Item", src, "custom_selected_components") if src else None
    if not raw:
        return ""
    try:
        import json as _json
        names = [c.get("item_name") or c.get("item_code") for c in _json.loads(raw)
                 if isinstance(c, dict) and not int(flt(c.get("removed")))]
    except Exception:
        return ""
    return ", ".join(n for n in names if n)


def _cancel_kds_rows(return_doc, ticket_invoice=None):
    """Mark the exact KDS lines (and their component rows) that a partial return took.
    A cancelled line is also set Ready so it never blocks Mark Done. An addition is cooked
    on the original order's ticket, so its return looks there and tries the added lines first."""
    original = ticket_invoice or return_doc.get("return_against")
    prefer_addition = bool(ticket_invoice and ticket_invoice != return_doc.get("return_against"))
    tickets = frappe.get_all(
        "KDS Order",
        filters={"sales_invoice": original, "status": ["in", ["Pending", "Preparing", "Ready"]]},
        pluck="name",
    )
    for ticket in tickets:
        rows = frappe.get_all(
            "KDS Order Item",
            filters={"parent": ticket, "parenttype": "KDS Order"},
            fields=["name", "item_code", "qty", "selected_components", "is_component", "is_cancelled", "is_addition"],
            order_by="idx asc",
        )
        for r in return_doc.get("items") or []:
            if not flt(r.get("qty")):
                continue
            src = r.get("sales_invoice_item")
            wanted = (frappe.db.get_value("Sales Invoice Item", src, "custom_selected_components") if src else "") or ""
            left = abs(flt(r.get("qty")))
            while left > 0.001:
                idx = _find_kds_row(rows, r.get("item_code"), wanted, prefer_addition)
                if idx is None:
                    break
                row = rows[idx]
                if flt(row.qty) - left > 0.001:
                    # Some pieces stay: the line goes on with what is left to prepare. Its
                    # components are per piece, so they do not change.
                    row.qty = flt(row.qty) - left
                    frappe.db.set_value("KDS Order Item", row.name, "qty", row.qty, update_modified=False)
                    break
                left -= flt(row.qty)
                targets = [row]
                for nxt in rows[idx + 1:]:
                    if not nxt.is_component:
                        break
                    targets.append(nxt)
                for t in targets:
                    frappe.db.set_value("KDS Order Item", t.name, {"is_cancelled": 1, "station_status": "Ready"}, update_modified=False)
                    t.is_cancelled = 1


def _find_kds_row(rows, item_code, wanted, prefer_addition=False):
    """Index of the KDS line a return row reverses: the same item with the same picked
    options first, then the same item. With prefer_addition, added lines are tried first."""
    for only_added in ([True, False] if prefer_addition else [False]):
        fallback = None
        for i, row in enumerate(rows):
            if row.is_component or row.is_cancelled or row.item_code != item_code:
                continue
            if only_added and not row.is_addition:
                continue
            if (row.selected_components or "") == wanted:
                return i
            if fallback is None:
                fallback = i
        if fallback is not None:
            return fallback
    return None


def _invoice_fully_returned(invoice):
    """True when submitted returns have taken back every item of this invoice."""
    sold = flt(frappe.db.sql(
        "SELECT IFNULL(SUM(qty), 0) FROM `tabSales Invoice Item` WHERE parent = %s", (invoice,)
    )[0][0])
    returned = flt(frappe.db.sql(
        "SELECT IFNULL(SUM(ABS(sii.qty)), 0) FROM `tabSales Invoice Item` sii "
        "JOIN `tabSales Invoice` si ON si.name = sii.parent "
        "WHERE si.return_against = %s AND si.is_return = 1 AND si.docstatus = 1",
        (invoice,),
    )[0][0])
    return sold > 0 and returned >= sold - 0.001


def _standing_additions(root, keep=None):
    """Additions that stay with the customer when the original order is returned whole: the
    ones the cashier kept, and the ones partly returned before (they never follow the order)."""
    keep = set(keep or [])
    standing = []
    for name in frappe.get_all(
        "Sales Invoice",
        filters={"custom_parent_order": root, "docstatus": 1, "is_return": 0},
        pluck="name",
    ):
        if name == root or _invoice_fully_returned(name):
            continue
        if name in keep or frappe.db.exists(
            "Sales Invoice", {"return_against": name, "docstatus": 1, "is_return": 1}
        ):
            standing.append(name)
    return standing


def _mark_kds_returned(original_name, source=None, reason=None, partial_items=None):
    """When an order is returned, flag its still-active KDS ticket as 'Returned' and
    stamp who returned it + why + when. The ticket stays on the kitchen screens (shown
    red with an alarm) until a cook dismisses it. Completed / Cancelled tickets are left
    untouched - only NOT-completed tickets are flagged.

    A PARTIAL return (partial_items given) keeps the ticket alive with its normal status,
    so the kitchen finishes the remaining items; it only records the cancelled items and
    raises a flag the board shows as an alert."""
    orders = frappe.get_all(
        "KDS Order",
        filters={"sales_invoice": original_name, "status": ["in", ["Pending", "Preparing", "Ready"]]},
        pluck="name",
    )
    for order in orders:
        try:
            if partial_items:
                current = frappe.db.get_value("KDS Order", order, "partial_return_items") or ""
                note = (current + "\n" if current else "") + "\n".join(partial_items)
                frappe.db.set_value(
                    "KDS Order", order,
                    {
                        "has_partial_return": 1,
                        "partial_return_items": note,
                        "returned_source": source or "User",
                        "return_reason": reason,
                        "returned_at": now_datetime(),
                    },
                )
                continue
            frappe.db.set_value(
                "KDS Order", order,
                {
                    "status": "Returned",
                    "returned_source": source or "User",
                    "return_reason": reason,
                    "returned_at": now_datetime(),
                },
            )
        except Exception:
            frappe.log_error(frappe.get_traceback(), "KDS Order Return Failed")
    return orders


@frappe.whitelist()
def dismiss_returned_order(kds_order):
    """A cook acknowledges a returned order — take it off the board (status Cancelled)."""
    row = frappe.db.get_value("KDS Order", kds_order, ["status", "branch"], as_dict=True)
    if not row:
        frappe.throw(_("KDS Order {0} not found.").format(kds_order))
    assert_kitchen_branch(row.branch)
    if row.status == "Returned":
        frappe.db.set_value("KDS Order", kds_order, "status", "Cancelled")
        frappe.publish_realtime(
            "kds_update",
            {"action": "returned_dismissed", "order": kds_order, "branch": row.branch},
            after_commit=True,
        )
    return {"status": "Cancelled"}


@frappe.whitelist()
def dismiss_partial_return(kds_order):
    """A cook acknowledges the cancelled items of a partly returned order. The ticket itself
    stays on the board so the remaining items are finished."""
    row = frappe.db.get_value("KDS Order", kds_order, ["has_partial_return", "branch"], as_dict=True)
    if not row:
        frappe.throw(_("KDS Order {0} not found.").format(kds_order))
    assert_kitchen_branch(row.branch)
    if row.has_partial_return:
        frappe.db.set_value("KDS Order", kds_order, {"has_partial_return": 0, "partial_return_items": ""})
        frappe.publish_realtime(
            "kds_update",
            {"action": "partial_return_dismissed", "order": kds_order, "branch": row.branch},
            after_commit=True,
        )
    return {"has_partial_return": 0}


@frappe.whitelist()
def acknowledge_kds_addition(kds_order):
    """A cook acknowledges the items that were added to an already-ticketed order —
    clears the alarm badge on the ticket (the appended rows themselves stay on the
    ticket, still marked `is_addition`, so it's clear what was added after the fact)."""
    row = frappe.db.get_value("KDS Order", kds_order, ["has_pending_addition", "branch"], as_dict=True)
    if not row:
        frappe.throw(_("KDS Order {0} not found.").format(kds_order))
    assert_kitchen_branch(row.branch)
    if row.has_pending_addition:
        frappe.db.set_value("KDS Order", kds_order, "has_pending_addition", 0)
        frappe.publish_realtime(
            "kds_update",
            {"action": "addition_acknowledged", "order": kds_order, "branch": row.branch},
            after_commit=True,
        )
    return {"has_pending_addition": 0}


def on_sales_invoice_submit(doc, method=None):
    # A Return / Credit Note reverses a sale — there is nothing for the kitchen to
    # prepare, so it must never raise a KDS ticket (an un-completable ticket would
    # otherwise block the POS Business Day from closing). But the kitchen still needs
    # to know a live order was reversed — flag the original's not-completed ticket
    # (shown red + alarm) and alert the KDS referencing the ORIGINAL order.
    if doc.get("is_return"):
        if doc.get("return_against"):
            source = doc.get("custom_return_source") or "User"
            # A return raised on the Call Center POS profile is a call-center return no
            # matter which button was used — reflect that on the KDS label.
            orig_profile = frappe.db.get_value("Sales Invoice", doc.get("return_against"), "pos_profile") or ""
            if "call center" in (doc.get("pos_profile") or "").lower() or "call center" in orig_profile.lower():
                source = "Call Center"
            reason = doc.get("remarks")
            target = doc.get("return_against")
            root = frappe.db.get_value("Sales Invoice", target, "custom_parent_order") or target
            if root != target:
                # An addition is cooked on the original order's ticket. Returning it takes only
                # its own lines; the rest of the order is still to be made. An addition returned
                # together with its order stays silent: the original's return alerts the kitchen.
                status = frappe.db.get_value(
                    "KDS Order", {"sales_invoice": root, "status": ["!=", "Cancelled"]}, "status"
                )
                if status not in ("Pending", "Preparing", "Ready") or doc.flags.get("ignore_addition_return_guard"):
                    return
                lines = _returned_items_if_partial(doc, force=True)
                _mark_kds_returned(root, source, reason, lines)
                _cancel_kds_rows(doc, root)
                _notify_kds_reversal("order_partially_returned", root, source, reason, lines)
                return
            # The ticket also carries the additions. While one of them stays, only the original's
            # lines are cancelled and the kitchen goes on with the addition.
            standing = _standing_additions(target, doc.flags.get("keep_additions"))
            partial = _returned_items_if_partial(doc, force=bool(standing))
            on_board = _mark_kds_returned(doc.get("return_against"), source, reason, partial)
            if partial:
                _cancel_kds_rows(doc)
            _notify_kds_reversal(
                "order_partially_returned" if partial else "order_returned",
                doc.get("return_against"), source, reason, partial, on_board=on_board,
            )
        return
    if frappe.db.exists("KDS Order", {"sales_invoice": doc.name}):
        return

    parent_invoice = doc.get("custom_parent_order")
    if parent_invoice:
        # This is a supplement invoice (items added to an already-placed order) — merge
        # its items into the ORIGINAL order's ticket instead of raising an independent
        # one, so the addition is visible on the main order for KDS and Dispatcher.
        try:
            merged = _merge_addition_into_kds_order(doc, parent_invoice)
        except Exception:
            frappe.log_error(frappe.get_traceback(), "KDS Order Addition Merge Failed")
            merged = False
        if merged:
            return
        # Parent has no mergeable ticket (e.g. already completed/cancelled off the board,
        # or the kitchen was never involved) — fall through and raise a normal ticket so
        # the addition is never silently lost.

    try:
        _create_kds_order(doc)
    except Exception:
        frappe.log_error(frappe.get_traceback(), "KDS Order Creation Failed")


def _unmerge_addition_from_kds_order(invoice_name, parent_invoice):
    """Cancelling a supplement invoice must pull its rows back off the original ticket.

    The rows live under the PARENT's ticket, so the plain cancel path below never sees
    them: they would stay on the board (kitchen keeps making cancelled food) and, on
    amend + re-submit, the amended invoice would append a second copy of every row."""
    parent_kds = frappe.db.get_value(
        "KDS Order", {"sales_invoice": parent_invoice, "status": ["!=", "Cancelled"]}, "name",
    )
    if not parent_kds:
        return False

    parent_doc = frappe.get_doc("KDS Order", parent_kds)
    remaining = [row for row in parent_doc.items if row.source_invoice != invoice_name]
    if len(remaining) == len(parent_doc.items):
        return False  # nothing of this invoice on the ticket

    parent_doc.items = remaining
    for idx, row in enumerate(parent_doc.items, start=1):
        row.idx = idx
    if not any(row.is_addition and row.station_status == "Pending" for row in parent_doc.items):
        parent_doc.has_pending_addition = 0
    parent_doc.save(ignore_permissions=True)

    frappe.publish_realtime(
        "kds_update",
        {
            "action": "addition_cancelled",
            "order": parent_doc.name,
            "invoice": parent_invoice,
            "branch": parent_doc.branch,
        },
        after_commit=True,
    )
    frappe.publish_realtime(
        "dispatch_desk_refresh",
        {"source": "kds", "invoice": parent_invoice, "action": "addition_cancelled"},
        after_commit=True,
    )
    return True


def on_sales_invoice_cancel(doc, method=None):
    """When a Sales Invoice is cancelled, cancel its KDS Order so it disappears
    from the kitchen (KDS) and dispatch screens."""
    parent_invoice = doc.get("custom_parent_order")
    if parent_invoice:
        try:
            _unmerge_addition_from_kds_order(doc.name, parent_invoice)
        except Exception:
            frappe.log_error(frappe.get_traceback(), "KDS Order Addition Unmerge Failed")

    orders = frappe.get_all(
        "KDS Order",
        filters={"sales_invoice": doc.name, "status": ["!=", "Cancelled"]},
        pluck="name",
    )
    on_board = bool(orders) and any(
        frappe.db.get_value("KDS Order", order, "status") != "Completed" for order in orders
    )
    for order in orders:
        try:
            frappe.db.set_value("KDS Order", order, "status", "Cancelled")
        except Exception:
            frappe.log_error(frappe.get_traceback(), "KDS Order Cancel Failed")

    if orders:
        frappe.publish_realtime(
            "kds_update",
            {
                "action": "order_cancelled",
                "invoice": doc.name,
                "number": doc.get("custom_number_order"),
                "branch": doc.get("branch"),
                "is_call_center": "call center" in (doc.get("pos_profile") or "").lower(),
                "on_board": on_board,
            },
            after_commit=True,
        )
        frappe.publish_realtime(
            "dispatch_desk_refresh",
            {"source": "kds", "invoice": doc.name},
            after_commit=True,
        )


def _format_component_options(comp):
    """One readable line of a component's variant attributes, e.g. "Size: Large".

    The section goes to the row's own section_name and add-ons to its addons field."""
    parts = []
    for attr in comp.get("attributes") or []:
        if isinstance(attr, dict) and attr.get("value"):
            parts.append("{0}: {1}".format(attr.get("attribute"), attr.get("value")))
    # Add-ons are not part of this line: they go to the row's own `addons` field (green)
    return " · ".join(parts)


def _addon_names(comp):
    """JSON list of the add-ons ordered with a component, for KDS Order Item.addons."""
    names = [a.get("item_name") or a.get("item_code") for a in comp.get("selected_addons") or [] if isinstance(a, dict)]
    return json.dumps(names) if names else ""


def _split_fixed_ingredients(ingredients):
    """Split recipe rows into (ingredients, fixed components).

    A fixed recipe row (Product Bundle Item.custom_is_fixed) is a built-in part of
    the meal — e.g. the fries in a meal — so the kitchen gets it as its own component
    row at its own station instead of a line in the ingredient list.
    """
    plain, fixed = [], []
    for ing in ingredients or []:
        if isinstance(ing, dict) and cint(ing.get("custom_is_fixed")):
            fixed.append({
                "item_code": ing.get("item_code"),
                "item_name": ing.get("item_name") or ing.get("item_code"),
                "quantity": flt(ing.get("qty")) or 1,
                "is_fixed": 1,
                "from_recipe": 1,
            })
        else:
            plain.append(ing)
    return plain, fixed


def _combo_default_picks(item_code):
    """The picks a nested combo makes on its own: its Fixed and Default Selected options.

    Used when a combo inside a combo reaches the kitchen without its own selection (it was
    a Fixed / Default Selected option, so the cashier never opened its picker) — otherwise
    the station would get the inner combo's name with none of its contents."""
    rows = frappe.get_all(
        "Combo Component",
        filters={"parent": item_code, "parenttype": "Item", "paused": 0, "section_paused": 0},
        fields=["item_code", "qty", "section_name", "is_fixed", "default_selected"],
        order_by="idx",
    )
    picks = []
    for r in rows:
        if not (cint(r.is_fixed) or cint(r.default_selected)):
            continue
        picks.append({
            "item_code": r.item_code,
            "item_name": frappe.get_cached_value("Item", r.item_code, "item_name") or r.item_code,
            "section": r.section_name or _("Default Section"),
            "quantity": flt(r.qty) or 1,
            "is_fixed": cint(r.is_fixed),
            "components": [],
        })
    return picks


def _mark_without(row, comp):
    """Record a fixed component the cashier took out ("Without") on the row it belongs to.

    It goes into that row's removed_ingredients, which every kitchen screen and the
    kitchen receipt already print; `without` lets the screens show "Without <item>"."""
    if row is None:
        return
    try:
        removed = json.loads(row.get("removed_ingredients") or "[]")
    except Exception:
        removed = []
    removed.append({
        "item_code": comp.get("item_code"),
        "item_name": comp.get("item_name") or comp.get("item_code"),
        "without": 1,
    })
    row["removed_ingredients"] = json.dumps(removed)


def _add_addon_name(row, comp):
    """An add-on of the combo itself (cheese on the sandwich) goes to the combo line's
    green add-ons, not a row of its own."""
    if row is None:
        return
    try:
        addons = json.loads(row.get("addons") or "[]")
    except Exception:
        addons = []
    addons.append(comp.get("item_name") or comp.get("item_code"))
    row["addons"] = json.dumps(addons)


def _add_ingredient_name(row, comp):
    """List a recipe line by name only under the row it belongs to (no grams on the ticket)."""
    if row is None:
        return
    try:
        ingredients = json.loads(row.get("ingredients") or "[]")
    except Exception:
        ingredients = []
    # `fixed` marks lines that used to be rows of their own; the Assembly screen lists only those
    ingredients.append({"item_code": comp.get("item_code"), "item_name": comp.get("item_name") or comp.get("item_code"), "fixed": 1})
    row["ingredients"] = json.dumps(ingredients)


def _sort_components(components, combo_code):
    """Ticket order for one level of a combo: the Combo Components table order (section
    first, then the item within it), not the order the cashier tapped; fixed parts last.
    Picks the table doesn't know keep their relative order (the sort is stable)."""
    if not combo_code or not components:
        return components or []
    rows = frappe.get_all(
        "Combo Component",
        filters={"parent": combo_code, "parenttype": "Item"},
        fields=["section_name", "item_code", "idx"],
        order_by="idx",
    )
    if not rows:
        variant_of = frappe.db.get_value("Item", combo_code, "variant_of")
        if variant_of:
            return _sort_components(components, variant_of)
    section_pos, item_pos = {}, {}
    for r in rows:
        section = r.section_name or _("Default Section")
        section_pos.setdefault(section, r.idx)
        item_pos.setdefault((section, r.item_code), r.idx)

    def key(comp):
        if not isinstance(comp, dict):
            return (2, 0, 0)
        section = comp.get("section") or ""
        pos = item_pos.get((section, comp.get("variant_of") or "")) or item_pos.get((section, comp.get("item_code")))
        return (1 if cint(comp.get("is_fixed")) else 0, section_pos.get(section, 10**6), pos or 10**6)

    return sorted(components, key=key)


def _append_component_rows(items_rows, components, combo_name, group_id, invoice_name,
                           is_addition, added_at, level=1, parent_component="", factor=1,
                           parent_row=None, combo_code=None):
    """Flatten a (possibly nested) combo selection into KDS rows in display order.

    Each row keeps the top-level combo name/group so existing screens still group
    it under its order line; component_level / parent_component describe nesting.
    Quantities inside a nested combo are multiplied by that combo's own quantity.
    """
    for comp in _sort_components(components, combo_code):
        if not isinstance(comp, dict):
            continue
        if cint(comp.get("removed")):
            # Fixed item marked "Without": nothing to prepare, shown on its parent instead
            _mark_without(parent_row, comp)
            continue
        if cint(comp.get("is_addon")):
            _add_addon_name(parent_row, comp)
            continue
        recipe_line = cint(comp.get("from_recipe")) and not comp.get("components")
        if recipe_line and not _get_item_kds_station(comp.get("item_code") or ""):
            # A recipe line (sauce, lettuce, bread…) is not something to prepare on its own:
            # the kitchen sees its name in the item's ingredient list, never its grams.
            _add_ingredient_name(parent_row, comp)
            continue
        comp_code = comp.get("item_code") or ""
        comp_station = _get_item_kds_station(comp_code)
        removed_names = comp.get("removed_ingredient_names") or []
        # A recipe line with its own station (the fries in a meal) is one portion per dish,
        # not its recipe weight
        qty = factor if recipe_line else flt(comp.get("quantity") or 1) * factor
        nested_picks = comp.get("components") or []
        if not nested_picks and level < 5:  # depth guard against a combo that contains itself
            nested_picks = _combo_default_picks(comp_code)
        # The client often sends an empty list for a component's recipe — read it
        # from the component's Product Bundle so the station still sees it.
        raw_ingredients = comp.get("ingredients") or ([] if nested_picks else _get_item_ingredients(comp_code))
        if not removed_names and comp.get("removed_ingredients"):
            code_to_name = {i["item_code"]: i.get("item_name", i["item_code"]) for i in raw_ingredients}
            removed_names = [code_to_name.get(c, c) for c in comp.get("removed_ingredients")]
        all_ingredients, fixed_children = _split_fixed_ingredients(raw_ingredients)
        children = nested_picks or fixed_children
        row_index = len(items_rows)
        items_rows.append({
            "item_code": comp_code,
            "item_name": comp.get("item_name") or comp_code,
            "kds_station": comp_station,
            "qty": qty,
            "is_special": 0,
            "special_notes": comp.get("notes") or "",
            # A nested combo with no station of its own is just a heading for its picks
            "station_status": "Pending" if comp_station else "Ready",
            "selected_components": "",
            "ingredients": json.dumps(all_ingredients) if all_ingredients and not nested_picks else "",
            "removed_ingredients": json.dumps(removed_names) if removed_names else "",
            "is_component": 1,
            "combo_item_name": combo_name,
            "combo_group_id": group_id,
            "component_level": level,
            "parent_component": parent_component,
            "component_options": _format_component_options(comp),
            "section_name": comp.get("section") or "",
            "is_fixed": 1 if cint(comp.get("is_fixed")) else 0,
            "addons": _addon_names(comp),
            "is_addition": 1 if is_addition else 0,
            "added_at": added_at,
            "source_invoice": invoice_name,
        })
        if children:
            _append_component_rows(
                items_rows, children, combo_name, group_id, invoice_name, is_addition, added_at,
                level=level + 1, parent_component=comp.get("item_name") or comp_code, factor=qty,
                parent_row=items_rows[row_index], combo_code=comp_code,
            )


def _build_kds_items_rows(doc, is_addition=False):
    """Build KDS Order Item rows from a Sales Invoice's items (expanding combo
    components). `is_addition` flags every row as having been added after the order
    was already sent to the kitchen — used when merging a supplement invoice's items
    into the original order's ticket."""
    added_at = now_datetime() if is_addition else None
    items_rows = []
    for item in doc.items:
        main_station = _get_item_kds_station(item.item_code)
        components_raw = item.get("custom_selected_components") or ""
        components = []
        if components_raw:
            try:
                components = json.loads(components_raw)
            except Exception:
                components = []

        # Group id links a parent row to its own components. It must be unique across
        # the WHOLE ticket, not just this invoice: a supplement invoice's items are merged
        # into the original ticket and its idx restarts at 1, so a bare idx would collide
        # with the original rows and the screens would render one set of components under
        # several parents (duplicated items).
        group_id = "{0}::{1}".format(doc.name, item.idx)

        # Fetch ingredients from Product Bundle (for standalone variant items); its
        # fixed rows go to the kitchen as components of this line.
        main_ingredients = [] if components else _get_item_ingredients(item.item_code)
        main_ingredients, fixed_components = _split_fixed_ingredients(main_ingredients)
        if not components:
            components = fixed_components

        # Main item — if it has no station and has components, mark Ready immediately
        # (the components carry the actual station work)
        main_status = "Ready" if (not main_station and components) else "Pending"

        # Convert removed_ingredients from item codes → item names using the ingredient list
        raw_removed = item.get("removed_ingredients") or ""
        removed_codes = []
        if raw_removed:
            try:
                removed_codes = json.loads(raw_removed) if isinstance(raw_removed, str) else raw_removed
            except Exception:
                removed_codes = []
        # Build a code→name map from fetched ingredients
        code_to_name = {i["item_code"]: i.get("item_name", i["item_code"]) for i in main_ingredients}
        removed_names = [code_to_name.get(c, c) for c in removed_codes] if removed_codes else []

        items_rows.append({
            "item_code": item.item_code,
            "item_name": item.item_name,
            "kds_station": main_station,
            "qty": item.qty,
            "is_special": 0,
            # Per-item note from the variant picker / checkout dialog (Sales Invoice Item.posa_notes)
            "special_notes": item.get("posa_notes") or "",
            "station_status": main_status,
            "selected_components": components_raw,
            "ingredients": json.dumps(main_ingredients) if main_ingredients else "",
            "removed_ingredients": json.dumps(removed_names) if removed_names else "",
            "is_component": 0,
            "combo_item_name": "",
            "combo_group_id": group_id,
            "component_level": 0,
            "is_addition": 1 if is_addition else 0,
            "added_at": added_at,
            "source_invoice": doc.name,
        })

        # Expand each component into its own KDS Order Item at its own station;
        # a nested combo's picks follow it one level deeper.
        _append_component_rows(
            items_rows, components, item.item_name, group_id, doc.name, is_addition, added_at,
            parent_row=items_rows[-1], combo_code=item.item_code,
        )

    return items_rows


def _next_order_no():
    """Next daily sequence number for the kitchen board.

    Derived from the highest number already issued today, not from a row count: a count
    repeats a number as soon as a ticket is deleted, and two tickets showing the same
    number look like a duplicated order on the screens."""
    highest = frappe.db.sql(
        """
        SELECT MAX(CAST(order_no AS UNSIGNED)) FROM `tabKDS Order`
        WHERE order_time >= %s
        """,
        frappe.utils.today(),
    )[0][0]
    return str(cint(highest) + 1).zfill(3)


def _create_kds_order(doc):
    settings = _get_settings_for_branch(doc.get("branch"))
    order_type = doc.get("custom_order_type") or ""
    target_min = _get_target_minutes(settings, order_type)
    now = now_datetime()

    order_no = _next_order_no()

    items_rows = _build_kds_items_rows(doc)

    kds_order = frappe.get_doc({
        "doctype": "KDS Order",
        "naming_series": "KDS-.YYYY.MM.DD.-",
        "sales_invoice": doc.name,
        "branch": doc.get("branch"),
        "order_no": order_no,
        "order_type": order_type,
        "custom_number_order": doc.get("custom_number_order") or "",
        "order_time": now,
        "target_minutes": target_min,
        "expected_ready_time": add_to_date(now, minutes=target_min),
        "status": "Pending",
        "items": items_rows,
    })
    kds_order.insert(ignore_permissions=True)

    frappe.publish_realtime(
        "kds_update",
        {
            "action": "new_order",
            "order": kds_order.name,
            "branch": doc.get("branch"),
        },
        after_commit=True,
    )


def _merge_addition_into_kds_order(doc, parent_invoice):
    """Merge a supplement invoice's items into the ORIGINAL order's still-active KDS
    ticket, flagging them as an addition. Returns True if merged, False if the parent
    has no mergeable ticket (caller should then raise a normal, independent ticket)."""
    parent_kds = frappe.db.get_value(
        "KDS Order", {"sales_invoice": parent_invoice, "status": ["!=", "Cancelled"]},
        ["name", "branch", "status"], as_dict=True,
    )
    if not parent_kds:
        return False

    if frappe.db.exists("KDS Order Item", {"parent": parent_kds.name, "source_invoice": doc.name}):
        # This supplement's rows are already on the ticket — the hook ran twice (retry,
        # re-submit). Merging again would duplicate every added item on the kitchen screen.
        return True

    new_rows = _build_kds_items_rows(doc, is_addition=True)
    if not new_rows:
        return True  # nothing to prepare (e.g. only non-stock/service lines) — no-op merge

    parent_doc = frappe.get_doc("KDS Order", parent_kds.name)
    for row in new_rows:
        parent_doc.append("items", row)

    # A finished ticket needs to go back in front of the kitchen for the new items;
    # an in-progress one just picks up the extra rows.
    if parent_doc.status in ("Completed", "Ready"):
        parent_doc.status = "Preparing"
    parent_doc.has_pending_addition = 1
    parent_doc.last_addition_time = now_datetime()
    parent_doc.save(ignore_permissions=True)

    frappe.publish_realtime(
        "kds_update",
        {
            "action": "order_supplemented",
            "order": parent_doc.name,
            "invoice": parent_invoice,
            "branch": parent_doc.branch,
        },
        after_commit=True,
    )
    frappe.publish_realtime(
        "dispatch_desk_refresh",
        {"source": "kds", "invoice": parent_invoice, "action": "order_supplemented"},
        after_commit=True,
    )

    try:
        from ecs_posnext.ecs_posnext.api.dispatcher import flag_delivery_addition
        flag_delivery_addition(parent_invoice, new_rows)
    except Exception:
        frappe.log_error(frappe.get_traceback(), "Dispatch Addition Flag Failed")

    return True


# ---------------------------------------------------------------------------
# Whitelisted API
# ---------------------------------------------------------------------------

@frappe.whitelist()
def get_kitchen_branches():
    """The branches whose kitchen screens this user may open."""
    allowed = kitchen_branches()
    branches = frappe.get_all("Branch", pluck="name", order_by="name asc")
    return [b for b in branches if allowed is None or b in allowed]


@frappe.whitelist()
def get_stations_summary():
    """Return all active stations with their pending order counts, in the branches this user may open."""
    stations = frappe.get_all(
        "KDS Station",
        filters={"is_active": 1},
        fields=["name", "station_name", "branch", "enable_special_print", "sort_order"],
        order_by="sort_order asc, station_name asc",
    )

    if not stations:
        return stations

    allowed = kitchen_branches()
    if allowed is not None:
        stations = [s for s in stations if not s.branch or s.branch in allowed]

    rows = frappe.db.sql(
        """
        SELECT koi.kds_station, COUNT(DISTINCT ko.name) AS pending_orders
        FROM `tabKDS Order Item` koi
        JOIN `tabKDS Order` ko ON ko.name = koi.parent
        WHERE koi.station_status = 'Pending'
          AND ko.status IN ('Pending', 'Preparing', 'Ready')
          {branch_cond}
        GROUP BY koi.kds_station
        """.format(branch_cond="" if allowed is None else "AND ko.branch IN %(branches)s"),
        {"branches": tuple(allowed or [""])},
        as_dict=True,
    )
    counts = {r.kds_station: r.pending_orders for r in rows}
    for s in stations:
        s["pending_orders"] = counts.get(s["station_name"], 0)

    return stations


@frappe.whitelist()
def get_settings(branch=None):
    settings = _get_settings_for_branch(branch)
    stations = frappe.get_all(
        "KDS Station",
        filters={"is_active": 1},
        fields=["name", "station_name", "branch", "enable_special_print", "sort_order"],
        order_by="sort_order asc",
    )
    return {"settings": settings, "stations": stations}


def _drop_return_orders(orders):
    """Remove tickets whose OWN linked Sales Invoice is a Return / Credit Note.

    A credit note has nothing to prepare and should never raise a ticket. The ORIGINAL
    order that was returned is NOT dropped here anymore — it is surfaced on the board with
    KDS status 'Returned' (shown red + alarm) so the kitchen notices, until dismissed."""
    inv_names = [o.get("sales_invoice") for o in orders if o.get("sales_invoice")]
    if not inv_names:
        return orders
    hidden = set(
        frappe.get_all("Sales Invoice", filters={"name": ["in", inv_names], "is_return": 1}, pluck="name")
    )
    return [o for o in orders if o.get("sales_invoice") not in hidden]


def _human_table(invoice):
    """The table number people know; the link id only for older invoices that lack it."""
    return invoice.get("custom_table_no") or invoice.get("custom_table_number")


GRAM_UOMS = ("Gram", "جرام")


def _add_units(orders):
    """Mark the rows whose quantity is a weight, so 400 g of rice does not read as 400 pieces.

    A meal's part is often an item counted in pieces that stands for one gram of the real one
    (a Product Bundle of a single gram)."""
    codes = list({i["item_code"] for o in orders for i in o.get("items") or [] if i.get("item_code")})
    if not codes:
        return
    grams = set(frappe.get_all(
        "Item", filters={"name": ["in", codes], "stock_uom": ["in", GRAM_UOMS]}, pluck="name"
    ))
    parts = {}
    for row in frappe.get_all(
        "Product Bundle Item",
        filters={"parent": ["in", codes], "parenttype": "Product Bundle"},
        fields=["parent", "qty", "uom"],
    ):
        parts.setdefault(row.parent, []).append(row)
    for code, rows in parts.items():
        if len(rows) == 1 and flt(rows[0].qty) == 1 and rows[0].uom in GRAM_UOMS:
            grams.add(code)
    for order in orders:
        for item in order.get("items") or []:
            if item.get("item_code") in grams:
                item["unit"] = "جم"


def _start_from_addition(orders):
    """An order the kitchen had finished is back only for what was added to it.

    Its earlier rows are marked `done_before` and its timer starts at the addition: the hour
    since the original order is not the kitchen's delay. The stored order_time never changes."""
    settings = {}
    for order in orders:
        done_at, added_at = order.get("completed_time"), order.get("last_addition_time")
        if not (done_at and added_at and get_datetime(added_at) > get_datetime(done_at)):
            continue
        branch = order.get("branch")
        if branch not in settings:
            settings[branch] = _get_settings_for_branch(branch)
        for item in order.get("items") or []:
            row_added = item.get("added_at") if item.get("is_addition") else None
            item["done_before"] = not (row_added and get_datetime(row_added) > get_datetime(done_at))
        if not cint(settings[branch].get("show_finished_items")):
            order["items"] = [item for item in order["items"] if not item["done_before"]]
        if cint(settings[branch].get("restart_timer_on_addition")):
            order["first_order_time"] = order["order_time"]
            order["order_time"] = added_at
    return sorted(orders, key=lambda o: get_datetime(o["order_time"]))


@frappe.whitelist()
def get_active_orders(branch=None):
    filters = {"status": ["in", ["Pending", "Preparing", "Ready", "Returned"]]}
    branch_filter = kitchen_branch_filter(branch)
    if branch_filter:
        filters["branch"] = branch_filter

    orders = frappe.get_all(
        "KDS Order",
        filters=filters,
        fields=[
            "name", "order_no", "custom_number_order", "sales_invoice", "branch",
            "order_time", "target_minutes", "expected_ready_time", "status", "order_type",
            "returned_source", "return_reason", "returned_at",
            "has_partial_return", "partial_return_items",
            "has_pending_addition", "last_addition_time", "completed_time",
        ],
        order_by="order_time asc",
        limit=200,
    )
    orders = _drop_return_orders(orders)

    for order in orders:
        order["items"] = frappe.get_all(
            "KDS Order Item",
            filters={"parent": order["name"]},
            fields=["name", "item_code", "item_name", "kds_station", "qty",
                    "is_special", "special_notes", "station_status",
                    "selected_components", "ingredients", "removed_ingredients",
                    "is_component", "combo_item_name", "combo_group_id",
                    "component_level", "parent_component", "component_options", "addons",
                    "section_name", "is_fixed",
                    "is_addition", "added_at", "is_cancelled"],
            order_by="idx asc",
        )

        # Enrich with display fields from the linked Sales Invoice (table / customer / rider)
        inv = order.get("sales_invoice")
        if inv:
            si = frappe.db.get_value(
                "Sales Invoice", inv,
                ["custom_table_number", "custom_table_no", "customer_name", "posa_notes",
                 "custom_payment_type", "outstanding_amount", "custom_third_party_referance_number"],
                as_dict=True,
            ) or {}
            # Show the human table number; fall back to the link id for older invoices.
            order["table_number"] = _human_table(si)
            order["customer_name"] = si.get("customer_name")
            order["order_note"] = si.get("posa_notes")
            order["custom_payment_type"] = si.get("custom_payment_type")
            order["outstanding_amount"] = si.get("outstanding_amount")
            # Talabat counter/window number (external reference) shown on the card.
            order["window_no"] = si.get("custom_third_party_referance_number")

            otype = (order.get("order_type") or "").lower()
            if otype == "talabat":
                order["rider"] = "Talabat"
            elif otype == "delivery":
                driver = frappe.db.get_value(
                    "Delivery Assignment",
                    {"order_reference": inv, "order_doctype": "Sales Invoice"},
                    "driver",
                )
                if driver:
                    order["rider"] = frappe.db.get_value("Driver", driver, "full_name") or driver

    _add_units(orders)
    return _start_from_addition(orders)


@frappe.whitelist()
def get_station_orders(station, branch=None):
    assert_kitchen_branch(branch)
    matching_parents = frappe.db.sql_list(
        """
        SELECT DISTINCT parent FROM `tabKDS Order Item`
        WHERE kds_station = %s AND station_status = 'Pending'
        """,
        station,
    )
    if not matching_parents:
        return []

    filters = {
        "name": ["in", matching_parents],
        "status": ["in", ["Pending", "Preparing", "Ready", "Returned"]],
    }
    branch_filter = kitchen_branch_filter(branch)
    if branch_filter:
        filters["branch"] = branch_filter

    orders = frappe.get_all(
        "KDS Order",
        filters=filters,
        fields=[
            "name", "order_no", "custom_number_order", "sales_invoice", "branch",
            "order_time", "target_minutes", "expected_ready_time", "status", "order_type",
            "returned_source", "return_reason", "returned_at",
            "has_partial_return", "partial_return_items",
            "has_pending_addition", "last_addition_time", "completed_time",
        ],
        order_by="order_time asc",
        limit=200,
    )
    orders = _drop_return_orders(orders)

    for order in orders:
        # Only rows still to be prepared here. A ticket can come back to a station when
        # items are added to it later; the rows this station already finished must not
        # reappear, or the cook makes them a second time.
        order["items"] = frappe.get_all(
            "KDS Order Item",
            filters={"parent": order["name"], "kds_station": station, "station_status": "Pending"},
            fields=["name", "item_code", "item_name", "kds_station", "qty",
                    "is_special", "special_notes", "station_status",
                    "selected_components", "ingredients", "removed_ingredients",
                    "is_component", "combo_item_name", "combo_group_id",
                    "component_level", "parent_component", "component_options", "addons",
                    "section_name", "is_fixed",
                    "is_addition", "added_at", "is_cancelled"],
            order_by="idx asc",
        )
        if (order.get("order_type") or "").lower() == "dine in" and order.get("sales_invoice"):
            order["table_number"] = _human_table(
                frappe.db.get_value(
                    "Sales Invoice", order["sales_invoice"], ["custom_table_no", "custom_table_number"], as_dict=True
                ) or {}
            )

    _add_units(orders)
    return _start_from_addition(orders)


@frappe.whitelist()
def complete_order(kds_order, force=0):
    doc = frappe.get_doc("KDS Order", kds_order)
    assert_kitchen_branch(doc.branch)
    if doc.status in ("Completed", "Cancelled", "Returned"):
        return {"status": doc.status}

    if frappe.utils.cint(force):
        # Mark all pending station items as Ready so station screens reflect completion
        frappe.db.sql(
            "UPDATE `tabKDS Order Item` SET station_status='Ready' WHERE parent=%s AND station_status='Pending'",
            kds_order,
        )

    # The alerts of this round are over: a later addition must not bring them back
    doc.db_set({
        "status": "Completed",
        "completed_time": now_datetime(),
        "has_pending_addition": 0,
        "has_partial_return": 0,
        "partial_return_items": "",
    })
    frappe.publish_realtime(
        "kds_update",
        {"action": "order_completed", "order": kds_order, "branch": doc.branch},
        after_commit=True,
    )
    frappe.publish_realtime(
        "dispatch_desk_refresh",
        {"source": "kds", "invoice": doc.sales_invoice},
        after_commit=True,
    )
    return {"status": "Completed"}


@frappe.whitelist()
def complete_station(kds_order, station):
    doc = frappe.get_doc("KDS Order", kds_order)
    assert_kitchen_branch(doc.branch)

    for item in doc.items:
        if item.kds_station == station and item.station_status == "Pending":
            frappe.db.set_value(
                "KDS Order Item", item.name, "station_status", "Ready"
            )

    # Only items with an assigned station count toward "ready"
    # Items without a station (e.g. main combo row) start as Ready and are excluded
    pending_count = frappe.db.sql(
        "SELECT COUNT(*) FROM `tabKDS Order Item` WHERE parent=%s AND station_status='Pending' AND kds_station IS NOT NULL AND kds_station!=''",
        kds_order,
    )[0][0]

    if doc.status not in ("Pending", "Preparing", "Ready"):
        # Returned, cancelled or finished meanwhile: it must not come back as Ready
        return {"pending_items": pending_count}

    if pending_count == 0:
        doc.db_set("status", "Ready")
        frappe.publish_realtime(
            "kds_update",
            {"action": "order_ready", "order": kds_order, "branch": doc.branch},
            after_commit=True,
        )
    else:
        frappe.publish_realtime(
            "kds_update",
            {"action": "station_done", "order": kds_order, "station": station, "branch": doc.branch},
            after_commit=True,
        )

    return {"pending_items": pending_count}
