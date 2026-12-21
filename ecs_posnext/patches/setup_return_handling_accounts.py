import frappe

# field -> (account name, parent group) for accounts created when missing
NEW_ACCOUNTS = {
    "return_wastage_expense_account": ("Wastage Expense", "Stock Expenses"),
    "return_employee_income_account": ("Employee Charge Income", "Indirect Income"),
}
# field -> existing account name, used as is when it exists
EXISTING_ACCOUNTS = {
    "return_employee_cogs_account": "Cost of Goods Sold",
    "return_employee_receivable_account": "Employee Receivables",
}


def _ensure_account(company, name, parent):
    full = f"{name} - {company.abbr}"
    if frappe.db.exists("Account", full):
        return full
    parent_full = f"{parent} - {company.abbr}"
    if not frappe.db.exists("Account", parent_full):
        frappe.log_error(f"Parent account {parent_full} not found, {full} not created", "Return handling accounts")
        return None
    doc = frappe.get_doc({
        "doctype": "Account", "account_name": name, "company": company.name,
        "parent_account": parent_full, "is_group": 0,
    })
    doc.insert(ignore_permissions=True)
    return doc.name


def execute():
    fields = list(NEW_ACCOUNTS) + list(EXISTING_ACCOUNTS)
    meta = frappe.get_meta("POS Settings")
    if not all(meta.has_field(f) for f in fields):
        return
    companies = frappe.get_all("Company", fields=["name", "abbr"])
    if len(companies) != 1:
        frappe.log_error("More than one company: set the return accounts by hand", "Return handling accounts")
        return
    company = companies[0]
    chosen = {f: _ensure_account(company, n, p) for f, (n, p) in NEW_ACCOUNTS.items()}
    for field, name in EXISTING_ACCOUNTS.items():
        full = f"{name} - {company.abbr}"
        chosen[field] = full if frappe.db.exists("Account", full) else None
    for record in frappe.get_all("POS Settings", pluck="name"):
        for field, account in chosen.items():
            if account and not frappe.db.get_value("POS Settings", record, field):
                frappe.db.set_value("POS Settings", record, field, account, update_modified=False)
