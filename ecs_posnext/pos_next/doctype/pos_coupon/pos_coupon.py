# Copyright (c) 2021, Youssef Restom and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import strip, flt
from frappe.utils import getdate, today


class POSCoupon(Document):
    def autoname(self):
        self.coupon_name = strip(self.coupon_name)
        self.name = self.coupon_name

        if not self.coupon_code:
            if self.coupon_type == "Promotional":
                self.coupon_code = "".join(i for i in self.coupon_name if not i.isdigit())[0:8].upper()
            elif self.coupon_type == "Gift Card":
                self.coupon_code = frappe.generate_hash()[:10].upper()

    def validate(self):
        # Gift Card validations
        if self.coupon_type == "Gift Card":
            self.maximum_use = 1
            if not self.customer:
                frappe.throw(_("Please select the customer for Gift Card."))

        # Discount validations
        if not self.discount_type:
            frappe.throw(_("Discount Type is required"))

        if self.discount_type == "Percentage":
            if not self.discount_percentage:
                frappe.throw(_("Discount Percentage is required"))
            if flt(self.discount_percentage) <= 0 or flt(self.discount_percentage) > 100:
                frappe.throw(_("Discount Percentage must be between 0 and 100"))
        elif self.discount_type == "Amount":
            if not self.discount_amount:
                frappe.throw(_("Discount Amount is required"))
            if flt(self.discount_amount) <= 0:
                frappe.throw(_("Discount Amount must be greater than 0"))

        # Minimum amount validation
        if self.min_amount and flt(self.min_amount) < 0:
            frappe.throw(_("Minimum Amount cannot be negative"))

        # Maximum discount validation
        if self.max_amount and flt(self.max_amount) <= 0:
            frappe.throw(_("Maximum Discount Amount must be greater than 0"))

        # Date validations
        if self.valid_from and self.valid_upto:
            if getdate(self.valid_from) > getdate(self.valid_upto):
                frappe.throw(_("Valid From date cannot be after Valid Until date"))

        # An amount coupon starts with its whole value as balance
        if self.is_new() and self.discount_type == "Amount" and self.meta.has_field("balance") and not flt(self.balance):
            self.balance = flt(self.discount_amount)


def has_balance_field():
    return frappe.get_meta("POS Coupon").has_field("balance")


def coupon_balance(coupon):
    """What is left to spend on an amount coupon, or None for a percentage coupon (or
    before the balance field exists)."""
    if coupon.get("discount_type") != "Amount" or not has_balance_field():
        return None
    return flt(coupon.get("balance"))


def coupon_usage_error(coupon):
    """Why a coupon can't be used any more, or None.

    An amount coupon is open while it has balance: an order smaller than the coupon
    leaves the rest for the same customer. Other coupons are open while their uses are
    below the maximum (0 = unlimited).
    """
    # Outside its validity window (expired or not started yet) it can't be used or listed
    on = getdate(today())
    if coupon.get("valid_from") and getdate(coupon.get("valid_from")) > on:
        return _("Sorry, this coupon code's validity has not started")
    if coupon.get("valid_upto") and getdate(coupon.get("valid_upto")) < on:
        return _("Sorry, this coupon code has expired")
    if coupon.get("disabled"):
        return _("Sorry, this coupon has been disabled")
    balance = coupon_balance(coupon)
    if balance is not None:
        return None if balance > 0.005 else _("Sorry, this coupon code has been fully redeemed")
    if coupon.get("maximum_use") and (coupon.get("used") or 0) >= coupon.get("maximum_use"):
        return _("Sorry, this coupon code has been fully redeemed")
    return None



DISPLAY_FIELDS = ("coupon_reason", "free_delivery", "free_delivery_territory", "free_delivery_amount")


def display_fields():
    """Coupon fields the POS lists show (name / reason, free delivery), once they exist."""
    meta = frappe.get_meta("POS Coupon")
    return [f for f in DISPLAY_FIELDS if meta.has_field(f)]


def free_delivery_info(coupon_name):
    """Free delivery granted by a coupon: {"include", "cap", "territory"}.

    From the coupon's Free Delivery fields; a coupon from before they existed falls back to
    its Compensation Coupon Request (Include Delivery Fees / Fees Amount / Territory).
    cap 0 = the whole fee; territory empty = any Territory.
    """
    none = {"include": 0, "cap": 0.0, "territory": None}
    if not coupon_name:
        return none
    if frappe.get_meta("POS Coupon").has_field("free_delivery"):
        c = frappe.db.get_value(
            "POS Coupon", coupon_name,
            ["free_delivery", "free_delivery_amount", "free_delivery_territory"], as_dict=True,
        )
        if c and c.free_delivery:
            return {"include": 1, "cap": flt(c.free_delivery_amount), "territory": c.free_delivery_territory or None}
    req = frappe.db.get_value(
        "Compensation Coupon Request", {"pos_coupon": coupon_name},
        ["include_fees", "fees_amount"]
        + (["territory"] if frappe.get_meta("Compensation Coupon Request").has_field("territory") else []),
        as_dict=True,
    )
    if req and req.include_fees:
        return {"include": 1, "cap": flt(req.fees_amount), "territory": req.get("territory") or None}
    return none


def territories_covered(territory):
    """The Territory and every Territory inside it (its delivery zones)."""
    if not territory:
        return []
    bounds = frappe.db.get_value("Territory", territory, ["lft", "rgt"], as_dict=True)
    if not bounds:
        return [territory]
    return frappe.get_all(
        "Territory", filters={"lft": [">=", bounds.lft], "rgt": ["<=", bounds.rgt]}, pluck="name"
    )


def free_delivery_applies(info, order_territory):
    """The coupon's free delivery covers an order delivered to `order_territory`."""
    if not info or not info.get("include"):
        return False
    if not info.get("territory"):
        return True
    return bool(order_territory) and order_territory in territories_covered(info["territory"])


def check_coupon_code(coupon_code, customer=None, company=None):
    """Validate and return coupon details"""
    res = {"coupon": None}

    if not frappe.db.exists("POS Coupon", {"coupon_code": coupon_code.upper()}):
        res["msg"] = _("Sorry, this coupon code does not exist")
        return res

    coupon = frappe.get_doc("POS Coupon", {"coupon_code": coupon_code.upper()})

    # Check if coupon is disabled
    if coupon.disabled:
        res["msg"] = _("Sorry, this coupon has been disabled")
        return res

    # Check validity dates
    if coupon.valid_from:
        if coupon.valid_from > getdate(today()):
            res["msg"] = _("Sorry, this coupon code's validity has not started")
            return res

    if coupon.valid_upto:
        if coupon.valid_upto < getdate(today()):
            res["msg"] = _("Sorry, this coupon code has expired")
            return res

    # Check usage limits (an amount coupon: its remaining balance)
    usage_error = coupon_usage_error(coupon)
    if usage_error:
        res["msg"] = usage_error
        return res

    # Check company
    if company and coupon.company != company:
        res["msg"] = _("Sorry, this coupon is not valid for this company")
        return res

    # Check customer (for Gift Cards)
    if coupon.coupon_type == "Gift Card" and coupon.customer:
        if not customer or coupon.customer != customer:
            res["msg"] = _("Sorry, this gift card is assigned to a specific customer")
            return res

    # Check one-time use per customer
    if coupon.one_use and customer:
        # Check if customer has already used this coupon
        used_count = frappe.db.count("POS Invoice", filters={
            "customer": customer,
            "coupon_code": coupon.coupon_code,
            "docstatus": 1
        })
        if used_count > 0:
            res["msg"] = _("Sorry, you have already used this coupon code")
            return res

    # All validations passed
    res["coupon"] = coupon
    res["valid"] = True

    return res


def apply_coupon_discount(coupon, cart_total, net_total=None):
    """Calculate discount amount based on coupon configuration"""
    from frappe.utils import flt

    # Determine the base amount for discount calculation
    base_amount = cart_total if coupon.apply_on == "Grand Total" else (net_total or cart_total)

    # Check minimum amount
    if coupon.min_amount and flt(base_amount) < flt(coupon.min_amount):
        return {
            "valid": False,
            "message": _("Minimum cart amount of {0} is required").format(frappe.format_value(coupon.min_amount, {"fieldtype": "Currency"})),
            "discount": 0
        }

    # Calculate discount
    discount = 0
    if coupon.discount_type == "Percentage":
        discount = flt(base_amount) * flt(coupon.discount_percentage) / 100
    elif coupon.discount_type == "Amount":
        balance = coupon_balance(coupon)
        discount = flt(coupon.discount_amount) if balance is None else balance

    # Apply maximum discount limit
    if coupon.max_amount and flt(discount) > flt(coupon.max_amount):
        discount = flt(coupon.max_amount)

    # Ensure discount doesn't exceed cart total
    if discount > base_amount:
        discount = base_amount

    return {
        "valid": True,
        "discount": discount,
        "discount_type": coupon.discount_type,
        "discount_percentage": coupon.discount_percentage if coupon.discount_type == "Percentage" else None,
        "apply_on": coupon.apply_on
    }


def increment_coupon_usage(coupon_code):
    """Increment the usage counter for a coupon"""
    try:
        coupon = frappe.get_doc("POS Coupon", {"coupon_code": coupon_code.upper()})
        coupon.used = (coupon.used or 0) + 1
        coupon.db_set('used', coupon.used)
        coupon.db_set('last_used_on', frappe.utils.now())
        frappe.db.commit()
        _mark_complaint_coupon_redeemed(coupon.name)
    except Exception as e:
        frappe.log_error(
            title="Coupon Usage Increment Failed",
            message=f"Failed to increment usage for coupon {coupon_code}: {str(e)}"
        )


def _mark_complaint_coupon_redeemed(pos_coupon_name):
    """If this coupon was minted as complaint compensation, flip the linked
    Customer Complaint to 'Coupon Redeemed' and write an audit log entry."""
    try:
        ccr_name = frappe.db.get_value("Compensation Coupon Request", {"pos_coupon": pos_coupon_name}, "name")
        if not ccr_name:
            return

        complaint = frappe.db.get_value("Compensation Coupon Request", ccr_name, "complaint")
        if complaint and frappe.db.exists("Customer Complaint", complaint):
            frappe.db.set_value("Customer Complaint", complaint, "status", "Coupon Redeemed")

        from ecs_posnext.api.business_day import log_pos_event
        log_pos_event(
            action="Coupon Redemption",
            reference_doctype="POS Coupon",
            reference_name=pos_coupon_name,
            reason=f"Compensation coupon redeemed at checkout (complaint {complaint or '-'})",
        )
    except Exception:
        frappe.log_error(frappe.get_traceback(), "Complaint Coupon Redemption Tracking Failed")


def record_coupon_redemption(coupon_code, invoice_doc):
    """Create a permanent record linking a redeemed coupon to the order it was used on.

    This is the data source for the Coupon Redemption Report and the customer's
    coupon usage count — POS Coupon itself only keeps a running counter, not history.
    """
    try:
        coupon = frappe.get_doc("POS Coupon", {"coupon_code": coupon_code.upper()})
        frappe.get_doc({
            "doctype": "POS Coupon Redemption",
            "coupon": coupon.name,
            "customer": invoice_doc.customer,
            "invoice_doctype": invoice_doc.doctype,
            "invoice_name": invoice_doc.name,
            "discount_type": coupon.discount_type,
            "discount_percentage": coupon.discount_percentage,
            "discount_amount": flt(invoice_doc.get("discount_amount") or 0),
            "redeemed_on": frappe.utils.now(),
        }).insert(ignore_permissions=True)
    except Exception as e:
        frappe.log_error(
            title="Coupon Redemption Recording Failed",
            message=f"Failed to record redemption for coupon {coupon_code}, invoice {invoice_doc.get('name')}: {str(e)}"
        )


def decrement_coupon_usage(coupon_code):
    """Decrement the usage counter for a coupon (for cancelled invoices)"""
    try:
        coupon = frappe.get_doc("POS Coupon", {"coupon_code": coupon_code.upper()})
        if coupon.used and coupon.used > 0:
            coupon.used = coupon.used - 1
            coupon.db_set('used', coupon.used)
            frappe.db.commit()
    except Exception as e:
        frappe.log_error(
            title="Coupon Usage Decrement Failed",
            message=f"Failed to decrement usage for coupon {coupon_code}: {str(e)}"
        )
