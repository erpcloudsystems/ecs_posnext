"""
POS Next Customer API
Handles customer search, creation, and management for POS operations
"""

import frappe
from frappe import _
from frappe.utils import cint


@frappe.whitelist()
def get_customers(search_term="", pos_profile=None, limit=20, modified_since=None):

    """
    Search customers for inline customer selection in POS.

    Args:
        search_term (str): Search query (name, mobile, or customer ID)
        pos_profile (str): POS Profile to filter by customer group
        limit (int): Maximum number of results to return
        modified_since (str): Fetch customers modified after this timestamp (ISO format)

    Returns:
        list: List of customer dictionaries with name, customer_name, mobile_no, email_id, disabled
    """
    try:
        frappe.logger().debug(
            f"get_customers called with search_term={search_term}, pos_profile={pos_profile}, limit={limit}, modified_since={modified_since}"
        )

        filters = {}

        # Filter by POS Profile customer group if specified
        if pos_profile:
            frappe.logger().debug(f"Loading POS Profile: {pos_profile}")
            profile_doc = frappe.get_cached_doc("POS Profile", pos_profile)
            # Check if customer_group field exists (it may not exist in all versions)
            if hasattr(profile_doc, "customer_group") and profile_doc.customer_group:
                filters["customer_group"] = profile_doc.customer_group
                frappe.logger().debug(f"Filtering by customer_group: {profile_doc.customer_group}")

        if modified_since:
            # Delta sync: include disabled customers so frontend can purge them
            filters["modified"] = [">=", modified_since]
        else:
            # Full fetch / search: only active customers
            filters["disabled"] = 0

        # Server-side search: match name / mobile / id (OR), always bounded.
        or_filters = None
        if search_term:
            term = f"%{search_term.strip()}%"
            or_filters = [
                ["customer_name", "like", term],
                ["mobile_no", "like", term],
                ["name", "like", term],
            ]
            # Search must stay bounded even if caller passed limit=0.
            customer_limit = limit if limit not in (None, 0) else 50
        else:
            customer_limit = (
                limit if limit not in (None, 0) else frappe.db.count("Customer", filters)
            )

        result = frappe.get_all(
            "Customer",
            filters=filters,
            or_filters=or_filters,
            fields=["name", "customer_name", "mobile_no", "email_id", "disabled"],
            limit=customer_limit,
            order_by="customer_name asc",
        )
        frappe.logger().debug(f"get_customers returned {len(result)} customers")
        return result
    except Exception as e:
        frappe.logger().error(f"Error in get_customers: {str(e)}")
        frappe.logger().error(frappe.get_traceback())
        frappe.throw(_("Error fetching customers: {0}").format(str(e)))


def _resolve_customer_group(customer_group=None, pos_profile=None):
    """
    Return a Customer Group a new customer can be saved under.

    ERPNext rejects group-type Customer Groups ("Cannot select a Group type
    Customer Group"), and the POS can send one (e.g. "Individual" is a group
    on VIM) or a name that doesn't exist on the site ("أفراد"). In that case
    fall back to the POS Profile's region (JED -> Jeddah, RUH -> Riyadh),
    then to Selling Settings' default customer group.
    """

    def usable(name):
        if not name:
            return False
        is_group = frappe.db.get_value("Customer Group", name, "is_group")
        return is_group is not None and not cint(is_group)

    if usable(customer_group):
        return customer_group

    profile = (pos_profile or "").upper()
    for marker, region_group in (("JED", "Jeddah"), ("RUH", "Riyadh")):
        if marker in profile and usable(region_group):
            return region_group

    default_group = frappe.db.get_single_value("Selling Settings", "customer_group")
    if usable(default_group):
        return default_group

    return frappe.db.get_value("Customer Group", {"is_group": 0}, "name", order_by="lft asc")


@frappe.whitelist()
def create_customer(
    customer_name,
    mobile_no=None,
    email_id=None,
    customer_group=None,
    territory="All Territories",
    company=None,
    tax_id=None,
    pos_profile=None,
):
    """
    Create a new customer from POS.

    Args:
        customer_name (str): Customer name (required)
        mobile_no (str): Mobile number (optional)
        email_id (str): Email address (optional)
        customer_group (str): Customer group (optional; invalid or group-type values fall back by region)
        territory (str): Territory (default: All Territories)
        company (str): Company (optional, used to auto-assign loyalty program)
        tax_id (str): Tax ID (optional)
        pos_profile (str): Active POS Profile (optional, picks the fallback group by region)

    Returns:
        dict: Created (or reactivated) customer document
    """
    customer_group = _resolve_customer_group(customer_group, pos_profile)
    # Check if user has permission to create customers
    if not frappe.has_permission("Customer", "create"):
        frappe.throw(_("You don't have permission to create customers"), frappe.PermissionError)

    if not customer_name:
        frappe.throw(_("Customer name is required"))

    # Auto-assign loyalty program based on company
    loyalty_program = None
    if company:
        loyalty_program = get_default_loyalty_program(company)

    # This site's Customer doctype has first_name/last_name as mandatory
    # custom fields (see ecs_posnext.api.build_booking._resolve_or_create_customer),
    # so they must be derived here too or Customer.insert() raises MandatoryError.
    name_parts = customer_name.strip().split(" ", 1)
    first_name = name_parts[0]
    last_name = name_parts[1] if len(name_parts) > 1 else name_parts[0]

    # Disabled customers are hidden from POS search (get_customers filters
    # disabled=0), so a cashier can't find them to re-enable manually. If a
    # disabled customer matches this mobile number or name, reactivate it
    # instead of trying to insert a new one (which otherwise fails or
    # silently creates a duplicate for the same person).
    existing_name = None
    if mobile_no:
        existing_name = frappe.db.get_value(
            "Customer", {"mobile_no": mobile_no, "disabled": 1}, "name"
        )
    if not existing_name:
        existing_name = frappe.db.get_value(
            "Customer", {"customer_name": customer_name, "disabled": 1}, "name"
        )

    if existing_name:
        customer = frappe.get_doc("Customer", existing_name)
        customer.disabled = 0
        customer.customer_name = customer_name
        customer.customer_group = customer_group or customer.customer_group
        customer.territory = territory or customer.territory
        customer.mobile_no = mobile_no or customer.mobile_no
        customer.email_id = email_id or customer.email_id
        customer.tax_id = tax_id or customer.tax_id
        customer.first_name = first_name
        customer.last_name = last_name
        if loyalty_program and not customer.loyalty_program:
            customer.loyalty_program = loyalty_program
        customer.save(ignore_permissions=True)
        return customer.as_dict()

    customer = frappe.get_doc(
        {
            "doctype": "Customer",
            "customer_name": customer_name,
            "customer_type": "Individual",
            "customer_group": customer_group,
            "territory": territory or "All Territories",
            "mobile_no": mobile_no or "",
            "email_id": email_id or "",
            "tax_id": tax_id or "",
            "loyalty_program": loyalty_program,
            "first_name": first_name,
            "last_name": last_name,
        }
    )

    customer.insert()

    return customer.as_dict()


def get_default_loyalty_program(company):
    """
    Get the default loyalty program for a company.
    Prefers programs with auto_opt_in enabled.

    Args:
        company (str): Company name

    Returns:
        str: Loyalty program name or None
    """
    # First try to find a loyalty program with auto_opt_in for the company
    loyalty_program = frappe.db.get_value(
        "Loyalty Program",
        {"company": company, "auto_opt_in": 1},
        "name"
    )

    if loyalty_program:
        return loyalty_program

    # Fallback: any loyalty program for the company
    loyalty_program = frappe.db.get_value(
        "Loyalty Program",
        {"company": company},
        "name"
    )

    return loyalty_program


def auto_assign_loyalty_program(doc, method=None):
    """
    Auto-assign loyalty program to newly created customers.
    Called as after_insert hook on Customer doctype.

    Uses the default_loyalty_program from POS Settings.
    If no loyalty program is configured in POS Settings, no auto-assignment occurs.

    Args:
        doc: Customer document
        method: Hook method name (not used)
    """
    # Skip if customer already has a loyalty program
    if doc.loyalty_program:
        return

    # Get loyalty program from POS Settings
    loyalty_program = get_default_loyalty_program_from_settings()

    if loyalty_program:
        # Use db_set to avoid triggering validate hooks again
        doc.db_set("loyalty_program", loyalty_program, update_modified=False)
        frappe.logger().info(
            f"Auto-assigned loyalty program '{loyalty_program}' to customer '{doc.name}'"
        )


def get_default_loyalty_program_from_settings():
    """
    Get the default loyalty program from POS Settings.
    Checks all enabled POS Settings and returns the first configured loyalty program.

    Returns:
        str: Loyalty program name or None if not configured
    """
    # Find POS Settings with default_loyalty_program set
    pos_settings = frappe.get_all(
        "POS Next Settings",
        filters={"enabled": 1, "default_loyalty_program": ["is", "set"]},
        fields=["default_loyalty_program"],
        limit=1
    )

    if pos_settings and pos_settings[0].get("default_loyalty_program"):
        return pos_settings[0].default_loyalty_program

    return None


@frappe.whitelist()
def get_customer_details(customer):
    """
    Get detailed customer information.

    Args:
        customer (str): Customer ID

    Returns:
        dict: Customer details
    """
    if not customer:
        frappe.throw(_("Customer is required"))

    return frappe.get_cached_doc("Customer", customer).as_dict()


@frappe.whitelist()
def get_customer_profile(customer):
    """Read-only profile for the POS: parent birthday, kids (name, birthday) and kids count."""
    if not customer or not frappe.db.exists("Customer", customer):
        frappe.throw(_("Customer {0} not found").format(customer))
    frappe.has_permission("Customer", "read", customer, throw=True)

    meta = frappe.get_meta("Customer")
    wanted = [
        f
        for f in (
            "customer_name",
            "mobile_no",
            "posa_birthday",
            "custom_birth_day",
            "custom_birth_month",
            "custom_new_number_of_children_boys",
            "custom_new_number_of_children_girls",
        )
        if f in ("customer_name", "mobile_no") or meta.has_field(f)
    ]
    values = frappe.db.get_value("Customer", customer, wanted, as_dict=True) or {}

    kids = []
    if meta.has_field("customer_family_detail"):
        rows = frappe.get_all(
            "Customer Family Detail",
            filters={"parent": customer, "parenttype": "Customer", "parentfield": "customer_family_detail"},
            fields=["child_name", "person_name", "first_name", "dob", "gender", "child", "adult"],
            order_by="idx asc",
        )
        for r in rows:
            if r.get("adult") and not r.get("child"):
                continue
            name = r.get("child_name") or r.get("person_name") or r.get("first_name")
            if not name and not r.get("dob"):
                continue
            kids.append({"name": name or "", "dob": r.get("dob"), "gender": r.get("gender") or ""})

    parent_birthday = values.get("posa_birthday")
    day, month = values.get("custom_birth_day"), values.get("custom_birth_month")

    return {
        "customer": customer,
        "customer_name": values.get("customer_name") or customer,
        "mobile_no": values.get("mobile_no") or "",
        "parent_birthday": parent_birthday,
        "birth_day": day if not parent_birthday else None,
        "birth_month": month if not parent_birthday else None,
        "kids": kids,
        "kids_count": len(kids),
        "boys": values.get("custom_new_number_of_children_boys") or "",
        "girls": values.get("custom_new_number_of_children_girls") or "",
    }


# ---------------------------------------------------------------------------
# Customer comments (ported from posawesome's Customer.vue)
#   - Permanent Comment: set from the Customer form, read-only in the POS
#   - Temporary Comment: the cashier can edit it from the POS
# Both are Customer custom fields (custom_permanent_comment / custom_temporary_comment).
# ---------------------------------------------------------------------------

_COMMENT_FIELDS = ("custom_permanent_comment", "custom_temporary_comment")


def _comment_fields_available():
    meta = frappe.get_meta("Customer")
    return all(meta.has_field(f) for f in _COMMENT_FIELDS)


@frappe.whitelist()
def get_customer_comments(customer):
    """Permanent + temporary comments of a customer (empty strings when unset)."""
    if not customer or not _comment_fields_available():
        return {"permanent_comment": "", "temporary_comment": ""}
    if not frappe.db.exists("Customer", customer):
        frappe.throw(_("Customer {0} not found").format(customer))
    values = frappe.db.get_value("Customer", customer, list(_COMMENT_FIELDS), as_dict=True) or {}
    return {
        "permanent_comment": values.get("custom_permanent_comment") or "",
        "temporary_comment": values.get("custom_temporary_comment") or "",
    }


@frappe.whitelist()
def save_customer_temporary_comment(customer, comment=None):
    """Save the temporary comment from the POS (the permanent one stays read-only)."""
    if not _comment_fields_available():
        frappe.throw(_("Customer comment fields are not set up on this site"))
    if not customer or not frappe.db.exists("Customer", customer):
        frappe.throw(_("Customer {0} not found").format(customer))
    comment = (comment or "").strip()
    frappe.db.set_value("Customer", customer, "custom_temporary_comment", comment or None)
    frappe.db.commit()
    return {"temporary_comment": comment}
