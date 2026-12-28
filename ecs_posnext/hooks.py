from ecs_posnext.utils import get_build_version

app_name = "ecs_posnext"
app_title = "POS Next"
app_publisher = "BrainWise"
app_description = "POS built on ERPNext that brings together real-time billing, stock management, multi-user access, offline mode, and direct ERP integration. Run your store or restaurant with confidence and control, while staying 100% open source."
app_email = "support@brainwise.me"
app_license = "agpl-3.0"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "ecs_posnext",
# 		"logo": "/assets/ecs_posnext/logo.png",
# 		"title": "POS Next",
# 		"route": "/ecs_posnext",
# 		"has_permission": "ecs_posnext.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# Get unique build version for cache busting
_asset_version = get_build_version()

# include js, css files in header of desk.html
app_include_css = f"/assets/ecs_posnext/css/mumo-desk-theme.css?v={_asset_version}"
# app_include_css = f"/assets/ecs_posnext/css/ecs_posnext.css?v={_asset_version}"
# app_include_js = f"/assets/ecs_posnext/js/ecs_posnext.js?v={_asset_version}"

# include js, css files in header of web template
# web_include_css = "/assets/ecs_posnext/css/ecs_posnext.css"
# web_include_js = "/assets/ecs_posnext/js/ecs_posnext.js"

# Mumo branding: favicon and splash screen for desk and website
website_context = {
	"favicon": "/assets/ecs_posnext/images/mumo/favicon-32.png",
	"splash_image": "/assets/ecs_posnext/images/mumo/mumo-mark.png",
}

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "ecs_posnext/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "ecs_posnext/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "ecs_posnext.utils.jinja_methods",
# 	"filters": "ecs_posnext.utils.jinja_filters"
# }

# Fixtures
# --------
fixtures = [
	{
		"dt": "Custom Field",
		"filters": [
			[
				"name",
				"in",
				[
					"Sales Invoice-posa_pos_opening_shift",
					"Sales Invoice-posa_is_printed",
					"Item-custom_company",
					"Item-custom_allow_rate_edit",
					"Item-custom_pos_sort_order",
					"Item-custom_allow_without",
					"Sales Invoice-custom_compensation_fee_waived",
					"Sales Invoice-custom_employee_charge_journal_entry",
					"Journal Entry-custom_return_invoice",
					"Journal Entry Account-custom_return_invoice",
					"Stock Entry-custom_employee",
					"Item Group-custom_pos_sort_order",
					"POS Profile-posa_cash_mode_of_payment",
					"POS Profile-posa_allow_delete",
					"POS Profile-posa_block_sale_beyond_available_qty",
					"Mode of Payment-is_wallet_payment",
					"Sales Invoice-custom_order_type",
					"POS Profile-custom_shift_start_time",
					"POS Profile-custom_shift_end_time",
					"Sales Invoice Item-posa_row_id",
					"Customer Complaint-custom_complaint_number",
					"Customer Complaint-custom_response_by",
					"Customer Complaint-custom_order_doctype",
					"Customer Complaint-custom_order_reference",
					"Customer Complaint-custom_pos_business_day",
					"Customer Complaint-custom_pos_cashier_shift",
					"Customer Complaint-custom_assigned_delivery",
					"Driver-dispatch_current_status",
					"Driver-dispatch_active_shift",
					"Payment Entry-custom_dispatch_shift",
					"Item-kds_station",
					"Sales Invoice Item-custom_selected_components",
					"Sales Invoice Item-is_bundle",
					"Sales Invoice Item-removed_ingredients",
					"Pricing Rule-custom_allowed_branches",
					"POS Profile-custom_business_day_section",
					"POS Profile-custom_enable_business_day_control",
					"POS Profile-custom_business_day_start_time",
					"POS Profile-custom_sales_cutoff_time",
					"POS Profile-custom_mandatory_closing_deadline_time",
					"POS Profile-custom_block_new_pos_opening_until_prev_closed",
					"POS Profile-custom_block_sales_after_cutoff",
					"POS Profile-custom_require_all_cashier_shifts_closed",
					"POS Profile-custom_require_no_unpaid_invoices",
					"POS Profile-custom_require_no_partly_paid_invoices",
					"POS Profile-custom_require_no_draft_orders",
					"POS Profile-custom_require_no_on_hold_orders",
					"POS Profile-custom_require_no_open_kds_orders",
					"POS Profile-custom_auto_close_business_day_when_ready",
					"POS Profile-custom_supervisor_opens_cashier_shifts",
					"Sales Invoice-custom_pos_business_day",
					"Sales Invoice-custom_pos_cashier_shift",
					"Payment Entry-custom_pos_business_day",
					"Payment Entry-custom_pos_cashier_shift",
					"Sales Invoice-custom_return_source",
					"Sales Invoice-custom_cancelled_by_manager",
					"Sales Invoice-custom_cancel_time",
					"Stock Entry-custom_wastage_invoice",
					"Stock Entry-custom_wastage_reason"
				]
			]
		]
	},
	{
		"dt": "Property Setter",
		"filters": [
			[
				"name",
				"in",
				[
					# Adds Insta Pay / Vodafone Cash to the invoice's Payment Type options.
					"Sales Invoice-custom_payment_type-options"
				]
			]
		]
	},
	{
		"dt": "Print Format",
		"filters": [
			[
				"name",
				"in",
				[
					"POS Next Receipt",
					"Cashier Closing Small Paper",
					"Barcode"
				]
			]
		]
	},
	# Site edits to standard workspaces (and new workspaces created under core modules).
	# Kept here so the frappe / erpnext / hrms repos stay clean; fixtures are imported
	# after the apps' own JSON on every migrate, so these versions win.
	# (Each record carries the v16 `type` field, which Frappe v16 requires.)
	{
		"dt": "Workspace",
		"filters": [
			[
				"name",
				"in",
				[
					"Accounting", "Assets", "Build", "Buying", "CRM", "ERPNext Integrations",
					"ERPNext Settings", "Employee Lifecycle", "Expense Claims", "Financial Reports",
					"HR", "Home", "Integrations", "Item Guide", "Leaves",
					"Maintenance Dept", "Manufacturing", "Payables", "Payroll", "Performance",
					"Projects", "Quality", "Receivables", "Recruitment", "Salary Payout", "Selling",
					"Shift & Attendance", "Stock", "Support", "Tax & Benefits", "Tools",
					"Users", "Website", "Welcome Workspace"
				]
			]
		]
	},
    {
        "dt": "Role",
        "filters": [
            ["role_name", "in", ["POSNext Cashier", "Kitchen", "POSNext Supervisor", "POSNext Branch Manager", "POSNext Operations Manager", "CallCenterAgent", "Call center supervisor", "Call center manager", "Deputy Call Center Manager"]]
        ]
    },
    {
        "dt": "Custom DocPerm",
        "filters": [
            ["role", "in", ["POSNext Cashier"]]
        ]
    }
]

# Installation
# ------------

# before_install = "ecs_posnext.install.before_install"
after_install = "ecs_posnext.install.after_install"
# after_migrate = "ecs_posnext.install.after_migrate"
after_migrate = ["ecs_posnext.install.after_migrate"]

extend_bootinfo = ["ecs_posnext.api.stopped_screens.add_to_boot"]

# Uninstallation
# ------------

before_uninstall = "ecs_posnext.uninstall.before_uninstall"
# after_uninstall = "ecs_posnext.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "ecs_posnext.utils.before_app_install"
# after_app_install = "ecs_posnext.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "ecs_posnext.utils.before_app_uninstall"
# after_app_uninstall = "ecs_posnext.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "ecs_posnext.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

permission_query_conditions = {
	"Delivery Assignment": "ecs_posnext.ecs_posnext.api.dispatcher.get_delivery_assignment_permission_conditions",
}

# Standard Queries
# ----------------
# Custom query for company-aware item filtering
standard_queries = {
	"Item": "ecs_posnext.validations.item_query"
}

# DocType Class
# ---------------
# Override standard doctype classes

override_doctype_class = {
	"Sales Invoice": "ecs_posnext.overrides.sales_invoice.CustomSalesInvoice"
}

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
	"User": {
		"validate": "ecs_posnext.overrides.user_name.user_set_full_name"
	},
	"Employee": {
		"validate": "ecs_posnext.overrides.user_name.employee_set_full_name"
	},
	"Item": {
		"validate": "ecs_posnext.validations.validate_item"
	},
	"Customer": {
		"after_insert": [
			"ecs_posnext.api.customers.auto_assign_loyalty_program",
			"ecs_posnext.realtime_events.emit_customer_event"
		],
		"on_update": "ecs_posnext.realtime_events.emit_customer_event",
		"on_trash": "ecs_posnext.realtime_events.emit_customer_event"
	},
	"Sales Invoice": {
		"validate": [
			"ecs_posnext.api.sales_invoice_hooks.validate",
			"ecs_posnext.api.sales_invoice_hooks.validate_talabat_payment_modes",
			"ecs_posnext.api.wallet.validate_wallet_payment",
			"ecs_posnext.api.business_day.guard_closed_business_day",
			# Cash refunds must sit on the branch's open cashier shift (blocks if none).
			"ecs_posnext.api.business_day.bind_cash_refund_on_validate",
			# A return reverses exactly the components its sale deducted (every combo level).
			"ecs_posnext.api.sales_invoice_hooks.mirror_return_packed_items",
			# After ERPNext computed it: a return settled on its original has no balance of its own.
			"ecs_posnext.api.sales_invoice_hooks.clear_settled_return_outstanding"
		],
		# Before ERPNext's validate computes outstanding: returns settle on the original
		# invoice whatever path created them.
		"before_validate": [
			"ecs_posnext.api.sales_invoice_hooks.settle_return_against_original",
			# A return keeps the original's order type and (current) payment type.
			"ecs_posnext.api.sales_invoice_hooks.inherit_return_order_and_payment_type"
		],
		"before_cancel": [
			"ecs_posnext.api.business_day.block_closed_period_invoice_cancel",
			"ecs_posnext.api.sales_invoice_hooks.before_cancel"
		],
		"on_submit": [
			"ecs_posnext.realtime_events.emit_stock_update_event",
			"ecs_posnext.realtime_events.emit_order_changed_event",
			"ecs_posnext.api.wallet.process_loyalty_to_wallet",
			# "ecs_posnext.api.sales_invoice_hooks.create_payment_entry_on_submit",
			"ecs_posnext.ecs_posnext.api.kds.on_sales_invoice_submit",
			"ecs_posnext.api.cashier_shift.flag_stale_closing_on_return",
			# An addition is a separate invoice — refresh what the driver must collect.
			"ecs_posnext.api.order_chain.sync_delivery_collection_on_addition",
			# A whole-order return takes its additions (separate invoices) with it.
			"ecs_posnext.api.order_chain.return_additions_with_order",
			# Coupon use: redemption record, balance, compensation JE; a full return gives it back.
			"ecs_posnext.api.coupon_redemption.on_submit",
			# Paid in full by its own rows with another method than expected: show the real one.
			"ecs_posnext.api.sales_invoice_hooks.sync_payment_type_on_submit"
		],
		"on_cancel": [
			"ecs_posnext.realtime_events.emit_stock_update_event",
			"ecs_posnext.realtime_events.emit_order_changed_event",
			"ecs_posnext.api.sales_invoice_hooks.cancel_payment_entries_on_cancel",
			"ecs_posnext.ecs_posnext.api.kds.on_sales_invoice_cancel",
			"ecs_posnext.api.coupon_redemption.on_cancel"
		],
		"after_insert": [
			"ecs_posnext.realtime_events.emit_invoice_created_event",
			"ecs_posnext.realtime_events.emit_order_changed_event",
		],
	},
	"POS Profile": {
		"on_update": "ecs_posnext.realtime_events.emit_pos_profile_updated_event"
	},
	# Screens that do what another one does take no new records (POS Stopped Screen)
	(
		"POS Closing Shift", "POS Super Closing", "POS Shift Group Closing", "Dispatch Shift",
		"Blind Inventory Count", "POS Cash Transfer", "POS Branch Expense",
	): {
		"before_insert": "ecs_posnext.api.stopped_screens.block_new_record"
	},
	"POS Opening Shift": {
		"before_insert": "ecs_posnext.api.stopped_screens.block_new_record",
		"on_submit": "ecs_posnext.api.cashier_shift.sync_cashier_shift_on_opening",
		"on_cancel": "ecs_posnext.api.cashier_shift.void_cashier_shift_on_opening_cancel"
	},
	# Closings may only be printed within their own business day (blocked afterwards).
	"POS Cashier Shift Closing": {
		"before_print": "ecs_posnext.api.closing_print_guard.before_print_closing"
	},
	"POS Business Day": {
		# Editing a CLOSED business day is blocked for branch roles (close transition allowed).
		"validate": "ecs_posnext.api.business_day.guard_closed_business_day",
		"before_print": "ecs_posnext.api.closing_print_guard.before_print_closing"
	},
	# On a closed business day, branch roles may CREATE Payment Entries (late COD) but may
	# not edit or cancel existing ones.
	"Payment Entry": {
		"validate": [
			"ecs_posnext.api.business_day.guard_closed_business_day",
			"ecs_posnext.api.sales_invoice_hooks.validate_talabat_payment_entry",
			# A collection must never be booked onto a shift that was already counted —
			# no reconciliation would ever see the money.
			"ecs_posnext.api.cashier_shift.redirect_collection_from_closed_shift"
		],
		"after_insert": "ecs_posnext.api.cashier_shift.log_shift_redirect",
		# A collection paid with another method updates the invoice's payment type (+ Version).
		"on_submit": "ecs_posnext.api.sales_invoice_hooks.sync_payment_type_from_payment_entry",
		"before_cancel": "ecs_posnext.api.business_day.guard_closed_business_day"
	}
}

# Scheduled Tasks
# ---------------

scheduler_events = {
	"cron": {
		"*/15 * * * *": [
			"ecs_posnext.api.business_day_scheduler.process_business_days",
		],
	},
	"hourly": [
		"ecs_posnext.tasks.branding_monitor.monitor_branding_integrity",
	],
	"daily": [

		"ecs_posnext.tasks.cleanup_expired_promotions.cleanup_expired_promotions",
		"ecs_posnext.tasks.branding_monitor.validate_all_active_sessions",
	],
	"monthly": [
		"ecs_posnext.tasks.branding_monitor.reset_tampering_counter",
	],
}

# Testing
# -------

# before_tests = "ecs_posnext.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "ecs_posnext.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "ecs_posnext.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["ecs_posnext.utils.before_request"]
# after_request = ["ecs_posnext.utils.after_request"]

# Job Events
# ----------
# before_job = ["ecs_posnext.utils.before_job"]
# after_job = ["ecs_posnext.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"ecs_posnext.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }


website_route_rules = [{'from_route': '/pos/<path:app_path>', 'to_route': 'pos'},]
