"""
POS Next craftsman lookup
Who served a customer on their latest visits, and when, looked up from the POS
by phone number, and a view-only look at the invoice of one of those visits.
"""

import frappe
from frappe import _
from frappe.utils import flt


# =============================================================================
# Customer's last craftsman
# =============================================================================

# Who may look up a customer's craftsman by phone number. Whitelisted methods
# bypass DocType permissions and this one reads invoices across every branch,
# so the role is checked explicitly.
LAST_CRAFTSMAN_ROLES = ("POSNext Cashier", "Branch Manager", "System Manager")

# Customers' mobile numbers are stored as 01xxxxxxxxx, +20-01xxxxxxxxx and a
# few other shapes, so numbers are compared on their last 10 digits. Junk
# values like "1" or "0" are shared by dozens of customers; requiring 10
# digits keeps a short entry from matching them.
PHONE_MATCH_DIGITS = 10

# Arabic-Indic (٠-٩) and Persian (۰-۹) digits, as typed on an Arabic keyboard
_LATIN_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# How many of the customer's latest visits with a craftsman are listed
VISITS_SHOWN = 5


def _check_lookup_allowed():
    """Stop unless the site turns the screen on and the user's role may use it."""
    from ecs_posnext.api.utilities import site_feature_enabled

    # Only for sites whose own app turns it on (posnext_last_craftsman hook): it
    # relies on the custom_sales_person item field and the craftsman designation
    if not site_feature_enabled("last_craftsman"):
        frappe.throw(_("Customer's Last Craftsman is not enabled on this site."), frappe.PermissionError)

    if not set(LAST_CRAFTSMAN_ROLES) & set(frappe.get_roles()):
        frappe.throw(
            _("You are not permitted to look up a customer's craftsman."),
            frappe.PermissionError,
        )


def _customers_by_mobile(mobile_no):
    """Names of the customers with this mobile number, matched on its last 10 digits."""
    digits = "".join(ch for ch in str(mobile_no or "").translate(_LATIN_DIGITS) if ch.isdigit())
    if len(digits) < PHONE_MATCH_DIGITS:
        frappe.throw(
            _("Enter the customer's mobile number (at least {0} digits).").format(PHONE_MATCH_DIGITS)
        )

    return frappe.db.sql_list(
        """
        select name from `tabCustomer`
        where right(regexp_replace(ifnull(mobile_no, ''), '[^0-9]', ''), %(n)s) = %(key)s
        """,
        {"n": PHONE_MATCH_DIGITS, "key": digits[-PHONE_MATCH_DIGITS:]},
    )


@frappe.whitelist()
def get_last_craftsman(mobile_no=None):
    """The customer's latest visits with a craftsman: date and craftsman name(s).

    The customer is found by mobile number, matched on its last 10 digits so
    every stored shape of the same number matches; when several customers share
    it, their invoices are taken together. A craftsman is a Sales Person whose
    Employee has the designation the POS uses for craftsmen. A visit is a
    submitted, non-return Sales Invoice with at least one craftsman, so a visit
    that was only a pedicure or a shampoo is skipped. Craftsmen are read from the
    item rows and, for older invoices that carry them only there, from the Sales
    Team.

    What was on a visit's invoice is read separately, by get_visit_invoice.

    Returns:
        dict: {"customer_found": bool,
               "visits": [{"invoice": name, "date": "YYYY-MM-DD",
                           "craftsmen": [name, ...]}, ...]}
               newest first, at most VISITS_SHOWN
    """
    from ecs_posnext.api.pos_profile import CRAFTSMAN_DESIGNATION

    _check_lookup_allowed()
    customers = _customers_by_mobile(mobile_no)
    if not customers:
        return {"customer_found": False, "visits": []}

    last_visits = frappe.db.sql(
        """
        select si.name, si.posting_date
        from `tabSales Invoice` si
        where si.docstatus = 1
            and si.is_return = 0
            and si.customer in %(customers)s
            and (
                exists (
                    select 1
                    from `tabSales Invoice Item` sii
                    join `tabSales Person` sp on sp.name = sii.custom_sales_person
                    join `tabEmployee` e on e.name = sp.employee
                    where sii.parent = si.name and e.designation = %(designation)s
                )
                or exists (
                    select 1
                    from `tabSales Team` st
                    join `tabSales Person` sp on sp.name = st.sales_person
                    join `tabEmployee` e on e.name = sp.employee
                    where st.parent = si.name
                        and st.parenttype = 'Sales Invoice'
                        and e.designation = %(designation)s
                )
            )
        order by si.posting_date desc, si.posting_time desc, si.creation desc
        limit %(limit)s
        """,
        {
            "customers": tuple(customers),
            "designation": CRAFTSMAN_DESIGNATION,
            "limit": VISITS_SHOWN,
        },
        as_dict=True,
    )
    if not last_visits:
        return {"customer_found": True, "visits": []}

    # Each invoice's craftsmen in the order they appear on it: item rows first,
    # then Sales Team
    rows = frappe.db.sql(
        """
        select x.invoice, coalesce(nullif(sp.sales_person_name, ''), sp.name) as craftsman
        from (
            select sii.parent as invoice, sii.custom_sales_person as sales_person, sii.idx as position
            from `tabSales Invoice Item` sii
            where sii.parent in %(invoices)s
            union all
            select st.parent, st.sales_person, 1000 + st.idx
            from `tabSales Team` st
            where st.parent in %(invoices)s and st.parenttype = 'Sales Invoice'
        ) x
        join `tabSales Person` sp on sp.name = x.sales_person
        join `tabEmployee` e on e.name = sp.employee
        where e.designation = %(designation)s
        group by x.invoice, sp.name, sp.sales_person_name
        order by x.invoice, min(x.position)
        """,
        {
            "invoices": tuple(visit.name for visit in last_visits),
            "designation": CRAFTSMAN_DESIGNATION,
        },
        as_dict=True,
    )
    craftsmen = {}
    for row in rows:
        craftsmen.setdefault(row.invoice, []).append(row.craftsman)

    return {
        "customer_found": True,
        "visits": [
            {
                "invoice": visit.name,
                "date": str(visit.posting_date),
                "craftsmen": craftsmen.get(visit.name, []),
            }
            for visit in last_visits
        ],
    }


@frappe.whitelist()
def get_visit_invoice(invoice=None, mobile_no=None):
    """What was on one visit's invoice, to look at only: services and discount.

    A customer's visits are listed from every branch, so get_invoice - which stops
    at the user's own branches - cannot be used here. Instead the invoice must belong
    to a customer with the mobile number that was searched, and only the fields the
    screen shows are returned: no payments, accounts or commissions.

    A discount is given in two ways and both are returned: on a service, when its rate
    is below its price list rate, and on the whole invoice (discount_amount). A rate
    above the price list is an extra charge, not a negative discount, so such a row
    keeps its own rate as the price.

    Returns:
        dict: {"invoice", "date", "branch", "customer_name", "currency",
               "items": [{"item_name", "craftsman", "qty", "price", "discount", "amount"}],
               "subtotal": before any discount, "item_discount", "invoice_discount",
               "total_discount", "taxes", "grand_total"}
    """
    _check_lookup_allowed()
    customers = _customers_by_mobile(mobile_no)

    doc = None
    if invoice and customers:
        doc = frappe.db.get_value(
            "Sales Invoice",
            {"name": str(invoice), "customer": ("in", customers), "docstatus": 1, "is_return": 0},
            [
                "name",
                "posting_date",
                "branch",
                "customer_name",
                "currency",
                "discount_amount",
                "total_taxes_and_charges",
                "grand_total",
            ],
            as_dict=True,
        )
    if not doc:
        frappe.throw(_("This invoice was not found for this customer."), frappe.DoesNotExistError)

    rows = frappe.db.sql(
        """
        select sii.item_name, sii.qty, sii.price_list_rate, sii.rate, sii.amount,
            coalesce(nullif(sp.sales_person_name, ''), sii.custom_sales_person) as craftsman
        from `tabSales Invoice Item` sii
        left join `tabSales Person` sp on sp.name = sii.custom_sales_person
        where sii.parent = %(invoice)s
        order by sii.idx
        """,
        {"invoice": doc.name},
        as_dict=True,
    )

    items = []
    for row in rows:
        price = max(flt(row.price_list_rate), flt(row.rate))
        items.append(
            {
                "item_name": row.item_name,
                "craftsman": row.craftsman or "",
                "qty": flt(row.qty),
                "price": price,
                "discount": flt((price - flt(row.rate)) * flt(row.qty), 2),
                "amount": flt(row.amount),
            }
        )

    item_discount = flt(sum(item["discount"] for item in items), 2)
    invoice_discount = flt(doc.discount_amount, 2)
    return {
        "invoice": doc.name,
        "date": str(doc.posting_date),
        "branch": doc.branch or "",
        "customer_name": doc.customer_name,
        "currency": doc.currency,
        "items": items,
        "subtotal": flt(sum(item["amount"] for item in items) + item_discount, 2),
        "item_discount": item_discount,
        "invoice_discount": invoice_discount,
        "total_discount": flt(item_discount + invoice_discount, 2),
        "taxes": flt(doc.total_taxes_and_charges, 2),
        "grand_total": flt(doc.grand_total, 2),
    }
