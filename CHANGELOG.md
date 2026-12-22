# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **View a visit's invoice from Customer's Last Craftsman**: pressing a craftsman's name shows that visit's invoice inside the same dialog: services with their craftsman, whether there is a discount (on a service and on the whole invoice) and the total. View only: no print, edit or cancel. New endpoint `ecs_posnext.api.craftsmen.get_visit_invoice`, for the same roles; the invoice must belong to a customer with the searched mobile number, and it works across branches like the visit list. `get_last_craftsman` now also returns each visit's `invoice`. Needs a restart
- **Customer birthday required** (off unless a site's app sets `posnext_customer_birthday_required = True`): a new customer needs a birthday (day and month) in the Create Customer dialog and in the payment dialog, which now asks for it when a new customer's name is typed there; online and offline. The message is always Arabic. A customer saved earlier without a birthday can still be edited, but one that has it cannot lose it. POS screens only: the Desk is not affected
- **Customer mobile check** (off unless a site's app sets `posnext_customer_mobile_check = True`): the Create Customer dialog and the payment dialog refuse a mobile number of fewer than 11 digits, and offline also one already used by a cached customer. The site's app does the server check; a customer synced from an offline sale carries `flags.from_offline_sync` so that check can let it through. Errors from creating or updating a customer now show the server's message only The refusal message is always Arabic, on English screens too. A number carried over from the customer search is now saved and checked even when Create is pressed before the dialog finished loading; before, the customer was saved without it
- **Customer's Last Craftsman**
  - New **scissors** icon in the POS management sidebar, directly below Reports. It opens a small dialog where the cashier types a customer's mobile number and gets back the customer's last 5 visits with a craftsman, newest first. Each row shows only the invoice date (DD/MM/YYYY) and the craftsman name(s), and the newest row is marked "Last Visit". Nothing else from the invoices is shown: no invoice number, amount, branch or services
  - The number is matched on its last 10 digits, so `01xxxxxxxxx`, `+20-01xxxxxxxxx` and Arabic-Indic digits all find the same customer. At least 10 digits are required, which keeps junk numbers like `1` or `0` (shared by dozens of customers) out. When several customers share the number, their invoices are taken together
  - A craftsman is a Sales Person whose Employee has the `صنايعى` designation, the same definition the POS uses to hide craftsmen who are not on shift. A visit is a submitted, non-return Sales Invoice, in any branch, with at least one craftsman, so a visit that was only a pedicure or a shampoo is skipped. When a visit had several craftsmen, all of them are shown on its row. Two invoices on the same day are two rows. A customer with fewer than 5 such visits gets what there is
  - Craftsmen are read from the item rows (`custom_sales_person`) and also from the Sales Team. 407 invoices from June to October carry them only on the Sales Team
  - New endpoint `ecs_posnext.api.craftsmen.get_last_craftsman`, returning `{customer_found, visits: [{date, craftsmen}]}` (at most `VISITS_SHOWN` = 5) and restricted to POSNext Cashier, Branch Manager and System Manager. It is in its own module so the running workers load it on first call without a restart
- **Multiple Payment (part card, part cash)**
  - New **Multiple Payment** button at the end of the Payment Method list in the payment dialog and One Page mode, for customers who pay part of an invoice by card and the rest in cash
  - Opens a popup with the invoice total and one amount field per payment method (wallet and Customer Credit excluded). With two methods, as on every branch profile, typing one amount fills the other with the rest of the total
  - **Confirm** is enabled only when the amounts add up to the total exactly and none is negative. The amounts replace whatever payment was entered, each method shows its amount on its button, and the cashier completes the sale as usual
  - The Sales Invoice gets one payment row per method. The CIB Visa commission entry is still charged on the Visa row only, and the closing shift totals each mode separately, so no server change was needed
  - The amounts are set directly rather than through the add-payment path, which in exact amount mode refuses a card amount below the remaining total. The physical-keyboard numpad is paused while the popup is open, so Enter on its buttons cannot complete the sale underneath
- **Correct the Mode of Payment of a POS Invoice**
  - Invoice History rows now carry an **Update** action that switches a sale between cash and card (and back) after it was rung up — the case where the cashier hits the wrong tender button
  - A POS invoice settles itself on submit, so the payment row cannot be edited in place: the cash/bank GL entry, the Payment Entry and the CIB Visa commission Journal Entry were all posted against the old mode. The correction cancels the invoice, which lets every `on_cancel` hook reverse the documents it created, then submits an **amendment** (`amended_from`) identical in every other respect with a single payment row for the new mode, so the same code that posted the original chain posts the corrected one. Cash → Visa gains the 1.5% commission entry; Visa → Cash loses it
  - The amendment keeps the original posting date, time and opening shift, so the correction stays in the period and the till it belongs to
  - Refuses anything the cancel-and-reissue cannot safely carry: drafts, returns, invoices that already have a credit note or an amendment, partly paid and credit sales, loyalty redemptions, wallet payments, and consolidated invoices. Cashiers are limited to invoices of their own open shift; the Administrator is not
  - If a Payment Entry or commission Journal Entry survives the cancellation — both hooks swallow their own errors so a failure there cannot block a cancel — the whole correction is rolled back rather than posting the money twice
  - The amendment carries a comment naming the user, the invoice it replaces and the modes it moved between
  - New endpoints `invoices.get_payment_mode_update_options` and `invoices.update_invoice_payment_mode`
- **Open Cash Drawer without an Invoice**
  - **F7** anywhere in the POS kicks the cash drawer open — for giving change, dropping a float or settling a Daily Payment, none of which should need a sale rung up first. Also available as **Open Cash Drawer** in the header user menu
  - The pulse is an ESC/POS `ESC p m t1 t2` command sent through the receipt printer, since the drawer is a solenoid on the printer's RJ11 port and has no connection of its own. QZ Tray must be running on the till, exactly as for silent printing; when it is not, the cashier is told why
  - Sent as hex rather than plain text: the pulse widths are bytes above 0x7F and a text encoding on the way to the printer would mangle them. Down-converted by `qz-tray.js` for the Windows 7 tills still on QZ Tray 2.0
  - New **Cash Drawer** block in POS Settings with a **Drawer Connector Pin** choice (pin 2, the default, or pin 5) and a **Test** button. Stored per till like the paper roll width, since the wiring belongs to the hardware in front of the cashier rather than to the POS Profile
  - Re-opens within a second of the last one are ignored — the drawer is still travelling, and a second toast only confuses
- **Half Day Correction for Marked Attendance**
  - The **Marked Attendance** list in the POS Employee Attendance dialog is no longer read-only: each row now offers a Half Day correction for the two cases that come up mid-shift
  - **Left Early** on a `Present` row and **Arrived Late** on an `Absent` row both change the day to `Half Day`; rows already on `Half Day`, `On Leave` or `Work From Home` offer no action
  - Every correction asks for confirmation first, because `Attendance.status` is not `allow_on_submit`: the submitted record is cancelled and re-created as an **amendment** (`amended_from`), so the original stays in place as history instead of being overwritten. The new row carries a comment naming the correction and the record it replaced
  - `late_entry` / `early_exit` are stamped on the amended row, which is what tells the two directions apart once both read `Half Day`
  - The POS craftsman gate reads `early_exit`: a craftsman who **left early** stops being selectable as a Sales Person, while a **late arrival** becomes selectable
  - New endpoint `employee_attendance.convert_attendance_to_half_day`, idempotent per (employee, date, reason). Employees whose record no longer matches the requested correction are reported back as skipped rather than aborting the batch
  - Restricted to **POSNext Cashier** and **System Manager**: cancelling a submitted HR record is a bigger step than marking an unmarked day, which stays open to any POS user
  - Offline-safe: queued as the new `attendance_half_day` operation type, deduplicated separately from the original Present/Absent marking for the same employee and date
- **Reports in POS**
  - New Single DocType **POS Report Settings** to select which reports appear in the POS, with per-row label, Feather icon, optional POS Profile scope, and an enable toggle (child table **POS Report Setting Item**); duplicate and disabled-report rows are rejected on save
  - Added a **Reports** icon to the POS management sidebar, directly below Employee Attendance
  - Reports dialog lists the configured reports (searchable); picking one opens it with its own filter bar, plus **Refresh**, **Excel**, **CSV** and **Print** buttons
  - Report filters are resolved server side in `ecs_posnext/api/reports.py`: the Report's Filters table when it has one, otherwise the `filters: [...]` literal parsed out of the report's client script (the POS has no desk bundle to evaluate it with). Link/MultiSelectList filters search the server, including filters whose doctype comes from a sibling filter (e.g. General Ledger's Party)
  - Export reuses the framework's `export_query` endpoint through a hidden iframe, so a POS export matches the desk byte for byte and a failed export cannot navigate the POS away mid-shift
  - Print renders the loaded rows into a landscape A4 layout with the applied filters, honouring RTL
  - Report permissions are enforced throughout: the report's own Roles table, `report` permission on its Ref DocType, and `export` permission before the export buttons are offered. Reports not listed in POS Report Settings cannot be run through these endpoints
  - Added **POS Report Settings** to the POSNext workspace under Configuration
- **POS Customer Inline Entry in Payment Dialog**
  - Removed mandatory customer selection popup that blocked checkout when no customer was selected
  - Added Customer Name and Mobile Number fields inline in the Complete Payment dialog, above the Sales Person section
  - Both fields support live search: typing in either field queries existing customers by name or mobile number and shows a dropdown of matches
  - Selecting a customer from the dropdown fills both fields and enables a link icon to open the customer record in a new tab
  - If the entered customer name does not match any existing customer, a new Customer record is automatically created on Complete Payment
  - If a customer is already selected in the cart, the fields are pre-filled with their name and mobile number
  - Customer fields are required (with red validation styling) only when the cart has no customer and the POS profile has no default customer
  - All existing payment dialog functionality (sales persons, payment methods, write-off, etc.) is preserved

### Fixed
- **Phone Number Typed in Customer Search Went Into the Name Field**
  - Searching a customer by phone, finding none and pressing **Add** opened the new-customer dialog with the number as the customer's name
  - The search text now goes in the **mobile** field when it is a phone number (digits, optionally with `+`, spaces or dashes; Arabic-Indic digits are accepted and converted), leaving the name for the cashier to type. Any other text still pre-fills the name
  - The number is stored with the country code like every number entered in the dialog (`+20-01xxxxxxxxx`)
  - The search text is now applied each time the dialog opens. Previously, typing the same text again after closing the dialog opened it empty
- **POS Attendance and Sales Persons Failed for Cashiers Without HR Permissions**
  - `POSNext Cashier` was granted no read permission on **Attendance** or **Shift Type**, so `get_employees` raised `PermissionError` and the Employee Attendance dialog could not load at all
  - The same Attendance read sits inside `get_sales_persons`, whose blanket `except Exception` turned the error into an empty list — so for a real cashier **every** sales person silently disappeared from the POS, not just craftsmen
  - Fixed by granting the role the permissions it actually needs rather than bypassing them: new **Custom DocPerm** fixture entries give `POSNext Cashier` **read** on `Attendance`, `Shift Type` and `Employee`, with `write`, `create`, `submit`, `cancel`, `amend` and `export` all left at 0. All three doctypes already carried Custom DocPerm rows, so the additions are purely additive and the standard HR permissions are untouched
  - Every query stays on `frappe.get_list`, so DocType permissions and User Permissions continue to apply to what a cashier can see. Writes keep using `ignore_permissions` behind the server-side role guard, so a cashier still cannot edit or cancel Attendance from the desk
- **Sales Persons Marked Half Day Disappeared From POS**
  - The POS craftsman gate only ever accepted `Present`, so a craftsman marked `Half Day` was hidden as if absent — whether the Half Day came from the POS attendance dialog, from HR, or from a half-day Leave Application
  - A `Half Day` now counts as being on shift, because it is emphatically not an absence. The single exception is a Half Day flagged `early_exit`, where the person is known to have gone home
- **Offline Customer Search & Creation in Payment Dialog**
  - `PaymentDialog.vue` now uses the shared `customerSearchStore` for customer search (same as the cart's customer search)
  - Name and mobile customer searches in the Complete Payment dialog work offline by filtering the cached customer list
  - Customer cache is loaded when the dialog opens, so dropdowns populate immediately even without connectivity
  - Creating a new customer while offline now caches the customer locally instead of calling `frappe.client.insert`; the backend creates the customer when the offline invoice syncs
- **Item Price Validity Filters**
  - Added `valid_from` and `valid_upto` date filters to all Item Price queries across `get_items()`, `get_items_bulk()`, `get_item_variants()`, and `search_by_barcode()` functions
  - POS now displays only currently valid prices, excluding expired or future-dated prices
  - Ensures price list rates match ERPNext's validity period logic
  - Added `ORDER BY modified DESC` and fixed price selection logic to ensure the most recently updated price is returned when multiple valid prices exist for the same item/price list/UOM (prevents older prices from overwriting newer ones)

### Changed
- **Client-specific POS screens are off unless the site's app turns them on**
  - ecs_posnext is shared by several clients. Four screens made for one client are now switched by hooks that a site's own app sets in its `hooks.py`; on a site without the hook the POS looks and behaves as it did before them:
    - `posnext_last_craftsman`: the scissors icon (Customer's Last Craftsman). Without it the icon is hidden and `get_last_craftsman` refuses the call, since it relies on the `custom_sales_person` item field and the `صنايعى` designation
    - `posnext_multiple_payment`: the Multiple Payment button in the payment dialog
    - `posnext_search_number_to_mobile`: a number typed in the customer search goes to the mobile field on Add. Without it the text goes to the name, set when the search text changes, as before
    - `posnext_arabic_birthday_months`: the birthday month grid with Arabic names. Without it the Month field is the earlier dropdown with month names in the UI language
  - `api/utilities.py`: `SITE_FEATURE_HOOKS`, `site_feature_enabled(feature)` and `site_feature_settings()`. The flags reach the screen as `enable_last_craftsman`, `enable_multiple_payment`, `enable_search_number_to_mobile` and `enable_arabic_birthday_months` in the POS settings (`bootstrap._get_pos_settings` and `POS Settings.get_pos_settings`, next to `disable_returns`), read through the `posSettings` store
- **Customer birthday month picker** (`CreateCustomerDialog.vue`)
  - Where `posnext_arabic_birthday_months` is on, the Month dropdown of the Birthday field in the POS create / edit customer dialog is a button that opens a 4 × 3 grid of the 12 months. Each month shows its number (`01` to `12`) with its Arabic name under it (يناير … ديسمبر), whatever the UI language; the button shows the chosen month the same way
  - The grid closes on a pick, on Escape and on a click outside it, and when the dialog is reset. The Day dropdown is unchanged
  - The value is still stored on `Customer.custom_birthday` as `DD-MM`. With no "empty month" entry any more, a birthday is cleared by setting the Day back to empty, which already saves no birthday
- **PaymentDialog.vue UI Refinements**
  - Removed numeric keypad section from payment dialog (desktop view)
  - Moved Sales Person selection from left column to top of right column, above payment methods
  - Payment method buttons now directly add the remaining amount on click (no separate Add button needed)
- **DailyPaymentManagement.vue Default Filters**
  - `from_date` and `to_date` filters now default to today's date instead of empty values
- **Return Flow: Cancel-and-Recreate Pattern**
  - Replaced "Create Return" button with "Cancel & Amend" in ReturnInvoiceDialog.vue
  - Return process now cancels the original Sales Invoice instead of creating a separate `is_return=1` invoice
  - If items remain after a partial return, a new Sales Invoice is created with only the remaining items
  - New invoice is created with proportional payments copied from the original, making it auto-paid
  - Existing `create_payment_entry_on_submit` hook creates Payment Entries automatically for the new invoice

## [1.15.1] - 2026-04-26

### Added
- **Agent & AI Workflow Infrastructure**
  - Created `chat/` directory to maintain structured AI-assisted development session logs
  - Added `chat/chat_log.md` as the canonical session log for all AI development sessions
  - Established session logging protocol: date, participants, topics, decisions, file changes, outcomes
  - Updated `.clauderc` agent file with mandatory pre-session reading instructions (README, CHANGELOG, all chat logs)
  - Added `## 🤖 Agent & AI Workflow` section to README documenting the new workflow structure

## [1.15.0] - 2026-02-06

### Added
- **Customer Credit Balance as Payment Method**
  - New "Add to Customer Credit Balance" option in return dialog — cashiers can choose between cash refund or adding credit to customer balance
  - Customer credit payment method — use positive credit balance (from returns/advances) as payment
  - New `allow_customer_credit_payment` POS Setting to enable credit balance payments
  - Race condition protection using SELECT FOR UPDATE for concurrent credit redemption
  - Optimistic locking with modified timestamps to prevent stale credit usage
  - Return type indicators in Invoice Details: blue "Added to Customer Credit" vs green "Cash Refund"
  - Separated credit calculation: regular invoice outstanding (debt) vs return invoice credit, preventing double-counting

- **Shift Duration Improvements**
  - Timezone-safe shift duration calculation — server sends `server_now` timestamp, frontend computes elapsed time without timezone mismatch
  - Multi-day shift display with proper formatting (e.g., "2 Days 3 Hours 15 Minutes")
  - Full word time labels on desktop: Hours, Minutes, Seconds with proper singular/plural handling
  - Shift timer pauses automatically when closing dialog is open
  - Idle warning when shift closing dialog stays open for over 1 minute

- **Enhanced Mobile Payment UI**
  - Physical keyboard input support (0-9, decimal, backspace, Enter) for payment numpad
  - Consistent payment method layout across cash and non-cash payment types
  - Context-aware quick amounts: ceiling/rounded denominations for cash, exact fractional amounts for non-cash
  - Quick amounts always visible with proper disabled states

### Changed
- **Sidebar Navigation**
  - Settings button moved to bottom of sidebar for better visual hierarchy
  - Removed empty Dashboard and Reports placeholder components

- **Code Quality**
  - Centralized `DEFAULT_CURRENCY` and `DEFAULT_LOCALE` constants, eliminating hardcoded "USD" and "en-US" strings
  - Removed redundant credit sale check from `get_available_credit` API — fetching existing credit no longer requires credit sale to be enabled
  - Removed duplicate return success message (was showing twice from both dialog and parent)

### Fixed
- **Returns & Refunds**
  - Use `net_rate` for accurate return refund calculation, properly accounting for coupon and invoice-level discounts
  - Display customer name and posting date in return dialog
  - Calculate effective rate for refunds including taxes and discounts — customers refunded exactly what they paid

- **Monetary Calculations**
  - Use `roundCurrency` consistently across all payment, return, edit, and draft dialogs
  - 3-decimal precision (`round3`) for rate calculations preventing floating-point rounding discrepancies
  - Backend uses `flt(..., 3)` for rate calculations matching frontend precision
  - Fixed decimal precision issues causing incorrect "PARTIAL PAYMENT" status on fully paid invoices

- **Write-Off Feature**
  - Implemented write-off for small remaining payment amounts with visual toggle UI
  - Centralized currency rounding using Frappe's `flt()` as single source of truth

- **Invoice History**
  - Integrated ReturnInvoiceDialog directly into InvoiceHistoryDialog (no nested modals)
  - Fixed pagination — "Load More" button now correctly appends results
  - Changed invoice sorting from creation date to modified date
  - Added `canCreateReturn()` check to hide return button for fully returned invoices

- **Barcode**
  - Handle absent barcode UOM price with proper conversion factor calculation
  - Cache calculated prices for consistency across barcode operations

- **ERPNext v15/v16 Compatibility**
  - Support both `post_change_gl_entries` field locations (Accounts Settings vs Singles table)
  - Support both v15 `make_gle_for_change_amount()` and v16 `get_gle_for_change_amount()` methods
  - Convert `get_stock_availability` from SQL string to Query Builder for Frappe 16

- **Shift Timer**
  - Fixed negative shift duration (-1 Hours -60 Minutes) caused by timezone mismatch between server and browser

- **Translations**
  - Added Arabic, Indonesian, and Portuguese translations for all new features

## [1.14.0] - 2026-01-25

### Added
- **Frappe 16 Compatibility**
  - Converted SQL queries to Query Builder for full Frappe 16 support
  - Updated item filtering conditions using Query Builder patterns
  - Replaced pypika date functions with frappe.utils for date filtering

- **Enhanced Barcode Support**
  - Added POS Barcode Rules DocType for configurable barcode parsing
  - Integrated barcode rules into POS Settings for centralized management
  - Implemented resolved barcode handling for weighted and priced items
  - Auto-select UOM based on single barcode presence
  - Enhanced barcode resolution with POS profile settings integration
  - Warehouse availability now supports barcode UOM conversion

- **Offline Mode Enhancements**
  - Added offline support for invoice history and unpaid invoices
  - Cache batch/serial data for offline selection
  - Enhanced Return Invoice dialog with offline support and optimizations
  - Eager variant caching with offline verification
  - Disable clear cache button when offline mode is active

- **Sales Person Management**
  - Enhanced sales person selection with validation and dropdown support
  - Keep dropdown open for multiple sales person selection

- **Permissions & Roles**
  - Added new roles and permissions for system and sales managers
  - Correct POS Settings permissions with create for managers
  - Moved POSNext Cashier permissions from fixtures to DocType definitions

- **Payment Improvements**
  - Added exact amount mode for payment processing
  - Optimized payment queries for better performance
  - Added Arabic translations for payment dialog
  - Extract shared constants and add payment composables
  - Add toast queue system for better notification management

- **Localization**
  - Added Indonesian translations
  - Updated terminology and translations
  - Corrected CSV escaping and RTL toast positioning

- **POS Settings**
  - Added use_exact_amount field with validation

### Changed
- **Promotions UX**
  - Improved item selection UX with searchable dropdowns
  - Added clear all functionality for promotion items
  - Expanded template items to include variants in eligibility check

- **Code Quality**
  - Improved code quality with shared utilities and consistent patterns
  - Standardized pricing and submission functions across frontend and backend
  - Replaced console.warn with logger utility
  - Replaced silent exception handling with proper error logging

### Fixed
- **InvoiceCart**
  - Prevented event propagation on quantity buttons and input fields

- **Returns**
  - Use ERPNext make_sales_return for proper sales_team handling
  - Set update_outstanding_for_self=0 for proper credit note handling

- **Batch Display**
  - Show actual batch quantities instead of hardcoded 999

- **Offers**
  - Expanded template items to include variants in eligibility check

- **Permissions**
  - Preserve standard ERPNext role permissions in Custom DocPerm fixtures

- **Payment**
  - Added mutex protection to prevent duplicate invoice submissions

- **User Display**
  - Prevent undefined initials when name has trailing spaces

- **Localization**
  - Removed 'id' from default locales in get_allowed_locales_from_settings
  - Fixed RTL toast positioning

- **Info Toast**
  - Added info toast type for informational messages

### DevOps
- Added stale issue/PR automation workflow
- Added comprehensive issue templates
- Added .claude/settings.json to gitignore

## [1.13.0] - 2026-01-07

### Added
- **POSNext Cashier Role & Permissions**
  - Created dedicated POSNext Cashier role for POS operations
  - Added custom permissions for Customer, Bin, Item, and Warehouse doctypes
  - Proper role-based access control for POS users

- **Offline Invoice Sync Enhancement**
  - Added deduplication mechanism for offline invoice synchronization
  - Prevents duplicate invoice creation during sync recovery
  - Defensive type checks and mutex for concurrent sync operations

- **Return Invoice Improvements**
  - Added item search functionality in Return Invoice Dialog
  - Improved code quality and user experience for returns

- **Shift Closing Enhancement**
  - Return invoices now included in shift closing calculations
  - More accurate end-of-day reporting

### Changed
- **Offers & Promotions Optimization**
  - Optimized apply_offers with batch queries for better performance
  - Added dynamic debounce for offer application
  - Support for standalone pricing rules in apply_offers
  - Validate min_qty against eligible item quantity instead of total cart
  - Ensures offers fetched before processing in mobile view
  - Added offline support for promotions with mixed conditions

- **Cart & Payment Improvements**
  - Corrected subtotal display for tax-inclusive mode
  - Enhanced mobile responsiveness and dynamic sizing in PaymentDialog
  - Restored Hold Order button functionality

- **Internationalization**
  - Fixed translation API and added missing translations
  - Improved i18n coverage across the application

- **Build & Dependencies**
  - Updated frappe-ui imports to use proper exports
  - Improved build compatibility

### Fixed
- **Offers System**
  - Fixed min_qty validation to check eligible item quantity, not total cart
  - Fixed standalone pricing rules not being applied correctly
  - Fixed offers not being fetched before processing in mobile view

- **Cart Display**
  - Fixed subtotal display in tax-inclusive mode showing incorrect values

- **Offline Sync**
  - Added defensive type checks preventing sync errors
  - Added mutex to prevent concurrent sync race conditions

- **UI/UX**
  - Fixed Hold Order button missing from cart (regression fix)
  - Enhanced mobile responsiveness in PaymentDialog

## [1.12.0] - 2025-12-18

### Added
- **Wallet & Loyalty Program System**
  - Implement wallet functionality with loyalty points conversion
  - Auto-assignment of loyalty programs for new customers
  - Auto-assignment of loyalty program on sales invoice validation
  - Partial payment support for wallet/loyalty points redemption
  - Enable Loyalty Program as master switch in Wallet & Loyalty settings
  - Comprehensive technical documentation for Wallet System

- **Customer Search Enhancements**
  - Enhanced customer search with autocomplete functionality
  - Frequent customers display for quick selection
  - Optimized click handler for instant response on frequent customers

- **Sales Order Support in POS**
  - Sales order settings and store methods exposure
  - Delivery date selection integrated into payment flow
  - Delivery date dialogue for order scheduling
  - Dropdown menu for selecting between sales order and sales invoice

- **POS Profile Management**
  - Create, update, and delete POS profiles via API
  - Whitelist decorators for POS profile functions
  - Enforce user company association on profile creation
  - Enhanced parameter parsing for profile operations

- **Customer Management**
  - Edit customer functionality directly from cart

- **Payment Dialog Improvements**
  - Two-column layout redesign with invoice summary
  - Long-press payment with new composable
  - Dynamic sizing and responsive design adjustments
  - Enhanced credit balance and additional discount display
  - Improved mobile UX

- **Localization**
  - Configurable language settings
  - Brazilian Portuguese (pt-BR) support
  - RTL-friendly SelectInput component

- **Warehouse & Stock**
  - Loading state and improved stock availability logic in WarehouseAvailabilityDialog
  - Optimized bundle availability calculation across warehouses
  - Improved stock visibility and translation in warehouse dialogs

- **Draft Invoice Features**
  - Print button for draft invoices
  - Auto-save active cart when switching drafts

- **Coupon Management**
  - Validate coupon endpoint for gift cards
  - Enhanced customer selection in coupon management

- **Settings Organization**
  - Split POS Settings into organized tabs

### Changed
- **Cart Operations**
  - Refactored updateQuantity function to improve item removal logic
  - Improved UOM selection UI and cart item handling

- **POS Profile Handling**
  - User company check utility moved to ecs_posnext utilities
  - Refactored payment, user, item group, and customer group handling in profile update
  - Simplified profile creation with enhanced parameter parsing
  - Cleaned up imports in POS profile API

### Fixed
- **Offers & Promotions**
  - Race condition causing offers applied but cart not updating
  - Made offer processing more dynamic and robust
  - Enhanced offer management with automatic application and improved notifications

- **Stock Validation**
  - Fixed stock validation and double-add issue in ItemsSelector
  - Skip stock validation for non-stock items

- **RTL & Translation**
  - RTL alignment and translation in ShiftOpeningDialog
  - RTL overlap in OffersDialog badge positioning

- **Drafts**
  - Prevent draft deletion on load
  - Populate drafts store to show drafts in Invoice Management

- **Sales Order Compatibility**
  - Fixed 'SalesOrder' object attribute errors (outstanding_amount, is_return, payments)
  - Fixed "Value missing for Sales Order: Customer" error
  - Fixed ReferenceError issues (usePOSCartStore, cartStore not defined)
  - Fixed TypeError for NoneType multiplication with float
  - Fixed sales order submission on checkout

- **Payment Dialog RTL**
  - Improved RTL support and mobile responsiveness in PaymentDialog

## [1.11.0] - 2025-12-07

### Added
- **Multi-UOM Cart Support**
  - Support for adding same item with different Units of Measure (UOMs) to cart
  - Each UOM line is tracked independently with its own quantity and rate
  - Quantity input field in UOM selection dialog for faster item entry

- **Enhanced Stock Display**
  - Real-time available stock now subtracts cart quantities from displayed stock
  - Stock display accounts for conversion factors when using different UOMs
  - Defensive checks for stock reservation calculations

- **Stock Lookup Across Warehouses**
  - New stock lookup dialog for checking item availability across all warehouses
  - Variant selection support in warehouse availability dialog

- **Speed Enhancements**
  - Clear customer search input field on click for faster customer selection
  - Clear item search bar on click for faster item search
  - Improved search UX for high-volume POS operations

### Changed
- **Subtotal Calculation**
  - Fixed subtotal recalculation when UOM changes mid-transaction
  - Cache rebuild after UOM change ensures accurate totals

- **RTL/LTR Compatibility**
  - Fixed contradicting RTL patterns in InvoiceDetailDialog
  - Added text-start class for proper RTL text alignment in ReturnInvoiceDialog
  - Removed manual RTL overrides that prevented natural mirroring

- **Invoice Display**
  - Show actual paid amount instead of grand total in invoice confirmation
  - Enhanced InvoiceCart layout for improved alignment of financial summaries

### Fixed
- **Pay on Account & Partial Payment**
  - Improved Pay on Account and Partial Payment handling in returns
  - Fixed payment flow for credit sale returns

- **Cart Operations with UOM**
  - Remove item by UOM works correctly for multi-UOM carts
  - Update quantity targets correct item line with same item_code but different UOM
  - Quantity validation ensures positive integer values

- **Customer Selection**
  - Prevent auto-select when clearing customer search field

- **Arabic Translations**
  - Fixed truncated translation key for cart requirements message
  - Keep POS Next brand name consistent across translations
  - Fixed "Apply Coupon" and "serials" translations for clarity

## [1.10.0] - 2025-11-28

### Added
- **Comprehensive Localization System**
  - Added locale management with Arabic translations for the entire POS application
  - Implemented LanguageSwitcher component integrated into POSHeader
  - User language change API with locale management in useLocale composable
  - Translation caching with IndexedDB for improved performance
  - Dynamic translation updates ensuring components re-render with selected language
  - Page reload mechanism to apply new translations consistently
  - Translation function calls added throughout the codebase for full i18n support

- **Sales Person Feature**
  - Implemented sales person selection and allocation in payment dialog
  - Sales person tracking in invoice processing for commission management

- **Enhanced Stock Validation**
  - Improved stock validation and item handling in cart and selection dialogs
  - Better error handling for stock-related operations

### Changed
- **RTL/LTR Support Improvements**
  - Enhanced RTL support for TextInput components with better layout alignment
  - Improved InvoiceDetailDialog RTL/mobile support with currency formatting
  - Standardized invoice status colors for both LTR and RTL layouts
  - Fixed RTL support for resizing behavior in POSSale component
  - Adjusted cache tooltip positioning and styling for RTL direction in POSHeader

- **Language Switcher UX**
  - Moved language switcher to user menu on mobile for a more compact header
  - Improved button and dropdown styles for better UI consistency

- **Serial Number Management**
  - Enhanced serial number management in POS for better tracking and selection

- **Layout and Spacing Improvements**
  - Refactored layout and spacing across UserMenu, POSHeader, ItemsSelector, and POSSale components
  - Improved overall UI consistency throughout the application

### Fixed
- **Dependency Updates**
  - Fixed frappe-ui dependency version format in package.json

- **POS Settings Configuration**
  - Removed problematic autoname field from POS settings configuration

- **Arabic Translations**
  - Updated Arabic translations for improved clarity and accuracy
  - Enhanced Arabic translations for invoices and item sorting functionality

## [1.9.0] - 2025-11-23

### Added
- **Country Code Selector for Customer Phone Numbers**
  - Added country code selector with flag icons for customer phone input
  - Visual country flag display for better user experience
  - Support for international phone number formats
- **Invoice Detail View**
  - Implemented comprehensive invoice detail view with proper API endpoints
  - Enhanced invoice information display and navigation
- **User Profile Management**
  - Added user profile image display in POS header
  - Implemented reactive user data management system
  - Real-time user information updates

### Changed
- **Print Functionality**
  - Updated print endpoint to use printview for better browser compatibility
  - Improved cross-browser printing experience
- **Node.js Version Update**
  - Updated Node.js version to 20 in CI workflow for better performance and security

### Fixed
- **Warehouse Availability Check**
  - Added warehouse availability check for out-of-stock items
  - Prevents selection of items not available in selected warehouse
- **Disabled Items Filtering**
  - Filter disabled items from Items Selector and search results
  - Only show active items available for sale
- **Customer API**
  - Fixed indentation in customer API for better code readability
  - Load all customers without hardcoded limit for better scalability
- **Return Invoice Dialog**
  - Enhanced return invoice dialog layout and status display
  - Adjusted dialog sizes for better UX across different screen sizes
  - Improved mobile responsiveness for return invoice dialog
- **Shift Dialog Navigation**
  - Navigate to POSSale when shift dialog is closed via X button
  - Better user flow when dismissing shift dialog
- **User Authentication Race Condition**
  - Resolved race condition where user appears as Guest after login
  - Fixed authentication state synchronization issues
- **Automatic Offer Validation**
  - Added automatic offer validation and removal when cart conditions change
  - Ensures promotional offers remain valid based on current cart state
- **Login Error Messages**
  - Show descriptive error message when inputting wrong credentials
  - Navigate to /pos when clicking cancel button of ShiftDialog

### Improved
- **Return Invoice UI**
  - Extracted payment icon utility for better code reusability
  - Improved return invoice UI consistency and styling
- **Cart UX Improvements**
  - **Customer Section:**
    - Added quick customer creation button next to search input
    - Large touch-friendly button (44px+) with user-plus icon
    - Improved search input with better sizing and rounded corners
    - Professional customer card design with gradient avatar
  - **Empty Cart Quick Actions:**
    - Implemented 2x3 grid with 6 action buttons
    - Quick access to: View Shift, Draft Invoices, Invoice History, Return Invoice, Close Shift, Create Customer
    - Icon backgrounds with subtle hover effects
    - Touch-friendly sizing meeting accessibility standards
  - **Cart Items Section:**
    - Relocated Offers & Coupon buttons to dedicated section below customer bar
    - Larger buttons with improved styling and badge visibility
    - Better spacing and padding throughout
  - **Action Buttons:**
    - Checkout and Hold Order now side-by-side (50/50 width)
    - Saves ~70px vertical space for more cart visibility
    - Consistent sizing and rounded styling
  - **Touch & Mobile Improvements:**
    - All buttons meet 44px+ minimum touch target
    - Increased padding and better text sizes
    - Consistent rounded styling and proper hover/active states

### Removed
- **POS Profile Feature Cleanup**
  - Removed create_pos_invoice_instead_of_sales_invoice feature from POS Profile
  - Simplified POS Profile configuration

## [1.8.0] - 2025-11-17

### Added
- **User-Controlled Sorting UI**
  - Added interactive sort dropdown with adjustments icon next to view controls
  - Toggle-based sorting: click to cycle between ascending/descending/none
  - Sort by name, quantity, item group, price, and item code
  - Visual feedback with active state icons and tooltips
  - Conditional sorting: only sorts when user explicitly triggers
  - Easy to extend with new sort fields
- **First/Last Page Navigation**
  - Added First/Last page navigation buttons to both grid and list views
  - First button (« on mobile) jumps to page 1
  - Last button (» on mobile) jumps to last page
  - Buttons disabled when already on first/last page

### Changed
- **Payment Methods Preloading**
  - Payment methods now always load at application startup
  - Ensures payment modes are available for offline mode
  - Removed conditional cache check that could skip loading
  - Added comprehensive logging for payment methods caching
  - Better offline reliability for payment processing

### Fixed
- **Payment Dialog UX Improvements**
  - Fixed payment amount increment step from 0.01 to 5 for better user experience
  - Changed increment applies to both payment entry inputs and custom amount fields
  - More logical increments for typical payment amounts
- **Payment Dialog Layout**
  - Fixed button alignment in payment dialog footer
  - All action buttons now appear on the same row
  - "Clear All" button positioned on left, action buttons on right
  - Improved visual consistency and professional appearance
- **Print Format Discount Display**
  - Fixed print format condition to handle negative discount_amount values
  - Changed condition from `> 0` to checking if discount exists
  - Added absolute value filter for correct display regardless of sign
  - Fixed issue where Frappe's print pipeline negates discount_amount causing display failure
- **Pagination Display Logic**
  - Fixed "All items loaded" message to only show on last page or when all items fit in one page
  - Previously showed incorrectly on first page
- **Browser Compatibility**
  - Fixed "crypto.randomUUID is not a function" error in POS Events Store
  - Implemented multi-tier UUID generation strategy for older browsers
  - RFC4122 v4 compliant fallback using Crypto API and Math.random()
  - Support for globalThis, window.crypto, and legacy environments

### Improved
- **Shift Closing Dialog Performance & Accessibility**
  - Fixed hideExpectedAmount reactivity bug using storeToRefs
  - Added comprehensive prop validation with type checking
  - Converted template function calls to computed properties for better performance
  - Extracted complex nested conditions to readable computed properties
  - Added ARIA labels for screen readers and keyboard navigation
  - Improved error handling with user-friendly messages and dismiss action
  - Added loading states and input validation
- **Item Sorting Implementation**
  - Refactored from 265 lines of repetitive code to 78 lines using v-for loop
  - 70% code reduction in dropdown implementation
  - Extracted sort configuration into SORT_OPTIONS and SORT_ICONS constants
  - O(n log n) sorting only on user action, not every render
  - Improved maintainability: new sort options require single array entry
- **Quantity-Based Sorting**
  - Items sorted by stock quantity in descending order (highest first)
  - Out-of-stock items automatically move to the bottom
  - Uses JavaScript's native Timsort algorithm for optimal performance
  - O(n log n) worst case, O(n) best case for nearly-sorted data
  - Performance: 100 items ~1ms, 500 items ~3ms, 1000 items ~5ms
  - Works for regular stock items and Product Bundles
- **Bundle Stock Display**
  - Show stock badge only for stock items and bundles
  - Display "N/A" for non-stock items in list view
  - Add bundle-specific UOM label in tooltips
  - Skip validation for batch/serial items (handled in dialog)
  - Differentiate error messages between bundles and regular items

## [1.7.1] - 2025-11-13

### Added
- **Workspace Reinstallation Migration**
  - Added migration hook to automatically reinstall workspace with latest configuration
  - Dynamic auto-discovery of all workspace JSON files in the workspace directory
  - Ensures workspace updates are applied during app upgrades
  - Comprehensive error handling and logging for workspace operations
- **Community Support Enhancement**
  - Added Telegram community link for real-time user communication and support
  - Reorganized Support & Community section in README for better visibility

### Fixed
- **Workspace Configuration**
  - Resolved workspace URL link validation error
  - Removed problematic Start POS URL link from workspace links section
  - URL links now properly supported only in shortcuts section

## [1.7.0] - 2025-11-11

### Added
- **Proactive Filter-Aware Caching with Real-time Sync**
  - Filter-aware caching strategy that checks POS Profile item group filters before loading
  - Fetches and caches ONLY items from filtered groups (90% reduction in data transfer)
  - Real-time cache synchronization via Socket.IO when POS Profile changes
  - Smart delta calculation for surgical cache updates (added/removed groups)
  - No manual cache clearing or page reload required
  - Transaction batching in offline worker (10x performance boost)
  - Query result caching with LRU eviction (5x faster repeated queries)
  - Index-optimized IndexedDB operations
  - Circuit breaker pattern for fault tolerance with exponential backoff retry
- **Free Items Support for Promotional Offers**
  - Added processFreeItems() to handle free item quantities from backend
  - Display free item badge (+X FREE) in cart UI
  - Include free items in total quantity count
  - Minimum quantity validation for offer eligibility
  - Reactive offer eligibility based on cart changes
- **Professional Documentation Enhancement**
  - Added 5 high-quality screenshots showcasing POS features
  - Created animated sales cycle GIF demonstrating complete workflow
  - Enhanced README with visual elements and comprehensive documentation

### Fixed
- **Item Group Filter and Toast Notifications**
  - Fixed empty items display when updating item group filters
  - Added forceServerFetch parameter to bypass cache and fetch fresh data
  - Migrated from frappe-ui toast to custom useToast composable
  - Reduced notification noise by removing low-value success notifications
  - Kept critical error and warning notifications only
- **IndexedDB and Caching Issues**
  - Fixed item_prices IndexedDB constraint violations
  - Added default "Standard" price_list for items missing one
  - Graceful error handling with individual record recovery
  - Fixed Dexie transaction API syntax

### Changed
- **Offers Module Refactoring**
  - Refactored offers.py with type hints and data classes
  - Removed unused coupon functions and pos_offer references
  - Fixed database column checks in promotions.py

## [1.6.1] - 2025-11-08

### Fixed
- **Tax-Inclusive Calculation**
  - Fixed issue where tax amounts were incorrectly shown as discounts in tax-inclusive mode
  - Frontend now sends correct gross amount (after discount, before tax extraction) to ERPNext
  - Proper tax calculation based on included_in_print_rate flag
  - Fixed both scenarios: items without discounts and items with discounts

## [1.6.0] - 2025-11-07

### Added
- **Overdue Invoice Status Support**
  - Added Overdue status filter with warning icon in Invoice Management
  - Overdue invoices now clearly identified with red styling
  - Separate filter button for quick access to overdue invoices
  - Added Overdue status to invoice filters component
- **Payment Source Audit Trail**
  - Payment history now shows source (POS vs Back Office) for better tracking
  - Differentiate between POS-created payments and back-office Payment Entries
  - Enhanced payment cards with color-coded source labels (blue for Back Office)
  - Added posting date to payment history for complete audit trail

### Changed
- **Time and Date Formatting**
  - Improved time formatting to handle both Date objects and time strings (HH:MM:SS format)
  - Standardized date format to DD/MM/YY across all invoice displays
  - Enhanced `formatTime()` composable with better string parsing
  - Added comprehensive JSDoc documentation for formatter functions
- **Status Display Refactoring**
  - Consolidated status display with reusable helper functions (`getStatusLabel`, `getStatusClass`)
  - Consistent status styling across all invoice components
  - Status labels now use proper terminology ("Partially Paid" instead of "Partly Paid")

### Improved
- **Backend Performance & Architecture (partial_payments.py)**
  - **Critical N+1 Query Fix**: Reduced payment history queries from O(n) to O(1) using batch fetching
  - **48x Performance Improvement**: Optimized invoice list loading with batch queries
  - Added company filter to Payment Ledger queries for multi-company performance (10-100x faster)
  - Implemented optional metadata fetching for 2x faster dashboard views
  - SQL queries now use COALESCE for NULL safety and proper aggregation
- **Security & Validation**
  - Comprehensive input validation on all API endpoints
  - POS Profile and Mode of Payment existence validation
  - String length limits to prevent DoS attacks
  - Query limit caps to prevent resource exhaustion (max 500 invoices)
  - Payment account validation before Payment Entry creation
- **Business Logic Validations**
  - Payment date cannot be before invoice date
  - Invoice state validation (submitted, not cancelled)
  - Total payment amount validation across multiple payments
  - Currency consistency checks
  - Amount tolerance for floating-point comparisons (0.01)
- **Error Handling & Reliability**
  - Transactional rollback for atomic payment operations
  - Automatic cancellation of partially-created payments on failure
  - Structured error logging with full context for debugging
  - Graceful degradation when payment metadata unavailable
  - Missing Payment Entry detection and logging
- **Code Quality & Maintainability**
  - Added constants and Enum for configuration (PaymentSource, AMOUNT_TOLERANCE, limits)
  - Comprehensive documentation with docstrings for all functions
  - Full type hints throughout Python API (typing.Dict, List, Optional)
  - Inline comments explaining business logic and ERPNext concepts
  - Performance notes for critical operations
  - Usage examples in docstrings

### Technical Details
- Payment Ledger now used as single source of truth for all payment tracking
- Batch fetching eliminates N+1 query problem in `get_payment_history()`
- Added `include_metadata` parameter for performance optimization
- Error recovery with automatic rollback on Payment Entry creation failure
- Module docstring with architecture explanation and best practices

### Performance Metrics
- Payment history for invoice with 10 payments: 21 queries → 3 queries (7x faster)
- Load 50 partial invoices: 2,550+ queries → 53 queries (48x faster)
- Summary statistics: O(n) → O(1) (constant time)
- Multi-company Payment Ledger query: 100x+ faster with proper indexing

## [1.5.0] - 2025-11-06

### Added
- **Default Customer Auto-Loading**
  - New `get_default_customer` API endpoint in POS Profile
  - Automatically loads default customer when POS opens if configured in POS Profile
  - Customer appears in cart immediately without manual selection
  - Maintains proper customer object structure matching manual selection

### Fixed
- **Original Price Display in Receipts and UI**
  - Fixed discount handling to preserve original `price_list_rate` in both UI and created invoices
  - Receipts now clearly show: quantity × original price = subtotal, then discount line, then final total
  - Backend receives correct net rate for accurate invoice totals
  - Print format updated to 80mm thermal receipt size instead of A4
  - Discount percentages now display with 2 decimal precision (was showing many decimal places)
  - Added comprehensive JSDoc documentation for pricing and discount calculation logic

### Changed
- **Dependency Version Pinning**
  - Pinned Vue version to exact 3.5.13 (removed caret) for better stability and reproducible builds

### Improved
- **Edit Item Dialog Decimal Quantity Support**
  - Quantity field now accepts decimal values (e.g., 0.5, 1.25, 2.75) matching cart behavior
  - Added smart step increment/decrement based on current quantity value
  - Improved input handling allowing free editing with validation only on blur
  - Supports very small quantities down to 0.0001
  - Added mobile-friendly decimal keyboard input mode
- **Currency Formatting in Edit Item Dialog**
  - Replaced raw currency codes (SAR, EGP, etc.) with proper currency symbols
  - All amounts now use consistent formatCurrency utility across the dialog
  - Rate field prefix displays currency symbol instead of code
  - Subtotal, discount, and total now properly formatted with locale support

## [1.4.0] - 2025-11-06

### Fixed
- **Item Query Function Whitelisting**
  - Fixed "Function not whitelisted" error when adding Tax Rules
  - Added `@frappe.whitelist()` decorator to `item_query` function
  - Parse JSON filters parameter when called from frontend
  - Remove mandatory company validation to allow global items
  - Set `custom_company` to empty string for new items without company
  - Fix demo data setup which creates items without company
  - Enabled global item selection across POS profiles
- **Mobile UI Layout**
  - Make footer fixed at bottom to prevent scrolling issues on mobile
  - Add responsive column widths to list view for better mobile experience
  - Fix vertical scrolling in ItemsSelector with proper min-height constraints
  - Move status messages inside table rows to span full width
  - Adjust floating cart button position to sit above fixed footer
  - Optimize column sizing: mobile (120px name, 70px rate/qty), tablet (180px), desktop (200px)

## [1.3.0] - 2025-11-05

### Added
- **BrainWise Branding API**
  - Implemented secure branding configuration API with validation
  - Centralized branding management system
- **POS Profile Custom Fields**
  - Added "Cash Mode of Payment" field to specify default cash payment method
  - Added "Block Sale Beyond Available Qty" field for stock control
  - Added "Allow Delete Draft Invoices" field for draft management permissions
- **Saudi Riyal Font Support**
  - Updated CSS to properly render Saudi Riyal currency symbol (ر.س)
  - Improved font rendering for Arabic text

## [1.2.0] - 2025-11-04

### Added
- **CSRF Token Synchronization**
  - Implemented CSRF token sync with offline worker for enhanced security
  - Ensures secure API calls from background workers
- **POSNext Workspace Configuration**
  - Added workspace links for enhanced navigation
  - Improved accessibility to POS features

### Changed
- **Project Documentation**
  - Updated project references for clarity and consistency
  - Improved inline documentation across codebase

### Fixed
- **Cart Data Processing**
  - Use `toRaw()` to prevent stale cached quantities in invoice data
  - Ensures fresh data is always used in calculations
- **Header Layout**
  - Removed `overflow-x-hidden` class from POSHeader for improved responsiveness

## [1.1.1] - 2025-10-29

### Added
- **Payment Dialog: Customer Credit/Outstanding Balance Display**
  - Real-time customer balance display with color-coded indicators
  - Green indicator for available credit
  - Red indicator for outstanding balance (amount owed)
  - Gray indicator for zero balance
  - Comprehensive balance information showing total outstanding, total credit, and net position
- **New API Endpoint: `get_customer_balance`**
  - Returns detailed customer balance including total outstanding, total credit, and net balance
  - Calculates from Sales Invoices and Payment Entries
  - Supports company-specific filtering
- **Payment Dialog: Dynamic Button States**
  - "Pay on Account" button automatically disables when payment entries are added
  - Button re-enables when all payments are removed
  - Prevents mixing regular payments with credit sales

### Changed
- **Payment Dialog Layout Reorganization**
  - Information section moved to top (payment summary, customer credit, discount, payment breakdown)
  - All payment action buttons consolidated at bottom
  - Clear visual separation between information and actions
  - "Pay on Account" button matches "Complete Payment" button styling
  - Button color scheme changed to warm orange tones (orange-600 enabled, orange-400 disabled)
- **Customer Credit Display**
  - Now fetches both available credit sources and overall balance
  - Shows comprehensive credit position instead of just available credit
  - Displays appropriate message based on balance status
- Payment action buttons positioned in dialog footer for better UX

### Fixed
- **Critical: Double discount bug** - Discounts were being applied twice (once in item rate, once in total calculation)
  - Frontend now correctly uses `price_list_rate` for subtotal calculations
  - Backend reverse-calculates `price_list_rate` from discounted rate to prevent double application
  - Example: Item with 10% discount now correctly shows 90.00 instead of 81.00
- **Customer credit not displaying correctly** - Credit was only showing available credit, not outstanding balance
- **"Disable Rounded Total" setting not working** - Backend was checking POS Profile instead of POS Settings
- **ReferenceError: couponCode is not defined** - Fixed undefined couponCode error in posCart.js when re-applying offers
  - Changed reference from non-existent `couponCode.value` to `appliedCoupon.value?.name`
- Subtotal calculation now uses original price before discount (fixes display inconsistency)
- "Pay on Account" button styling now matches other action buttons

### Improved
- Improved discount calculation logic with comprehensive documentation
- Added validation to prevent invalid discount percentages (now clamped to 0-100%)
- Enhanced error handling for rounding setting retrieval
- Added data integrity checks (price_list_rate must be >= rate)
- Added detailed inline documentation for discount calculation flow
- Code cleanup with better comments explaining critical logic
- Separated discount calculation into clearly documented sections
- Payment dialog now provides clearer visual feedback for button states

## [1.1.0] - 2025-10-28

### Added
- Real-time settings updates without page reload using Pinia event system
- Event-driven architecture for settings changes (pricing, sales operations, display)
- Missing fields to POS Settings DocType: `allow_user_to_edit_item_discount` and `disable_rounded_total`
- Settings event listeners in POSSale component for immediate UI updates
- Display settings change detection and event emission
- Toast notifications for settings changes to provide user feedback
- Comprehensive CHANGELOG.md following Keep a Changelog format

### Changed
- Settings now update immediately in all components without requiring page refresh
- POS Settings store now includes `reloadSettings()` method for forced refresh
- Event detection system now includes all pricing and display fields

### Fixed
- "Allow Item Discount" setting not persisting to database
- "Disable Rounded Total" setting not persisting to database
- Settings reverting to defaults after page refresh

## [1.0.2] - 2025-10-28

### Added
- App version display in POS header with enhanced styling
- UOM pricing logic with conversion factor support

### Changed
- Enhanced POS header to display current application version
- Updated UOM pricing calculations to account for conversion factors

## [1.0.1] - 2025-10-27

### Added
- Invoice filtering logic and store management
- Partial Payments feature in POS
- Stock validation and event-driven settings management
- Word-order independent search for cached items
- Referral code management with validation and coupon generation
- Fuzzy word-order independent item search
- Periodic stock sync functionality
- Performance optimizations for low-end devices
- Developer tooling for debugging

### Changed
- Improved search functionality with fuzzy matching and relevance scoring
- Enhanced offline mode and UI responsiveness
- Optimized ItemsSelector component for better performance
- Improved list view functionality

### Fixed
- Stock badge synchronization issue
- Stock reservations preservation during refresh
- Warehouse change detection
- Logger.success error in Web Worker context
- High-priority performance and memory issues

## [1.0.0] - Initial Release

### Added
- Core POS functionality
- Offline mode support
- Invoice management
- Customer management
- Item search and selection
- Payment processing
- Shift management
- Stock tracking

[Unreleased]: https://github.com/BrainWise-DEV/POSNext/compare/v1.15.0...HEAD
[1.15.0]: https://github.com/BrainWise-DEV/POSNext/compare/v1.14.0...v1.15.0
[1.14.0]: https://github.com/BrainWise-DEV/POSNext/compare/v1.13.0...v1.14.0
[1.13.0]: https://github.com/BrainWise-DEV/POSNext/compare/v1.12.0...v1.13.0
[1.12.0]: https://github.com/BrainWise-DEV/POSNext/compare/v1.11.0...v1.12.0
[1.11.0]: https://github.com/BrainWise-DEV/POSNext/compare/v1.10.0...v1.11.0
[1.10.0]: https://github.com/BrainWise-DEV/POSNext/compare/v1.9.0...v1.10.0
[1.9.0]: https://github.com/BrainWise-DEV/POSNext/compare/v1.8.0...v1.9.0
[1.8.0]: https://github.com/BrainWise-DEV/POSNext/compare/v1.7.1...v1.8.0
[1.7.1]: https://github.com/BrainWise-DEV/POSNext/compare/v1.7.0...v1.7.1
[1.7.0]: https://github.com/BrainWise-DEV/POSNext/compare/v1.6.1...v1.7.0
[1.6.1]: https://github.com/BrainWise-DEV/POSNext/compare/v1.6.0...v1.6.1
[1.6.0]: https://github.com/BrainWise-DEV/POSNext/compare/v1.5.0...v1.6.0
[1.5.0]: https://github.com/BrainWise-DEV/POSNext/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/BrainWise-DEV/POSNext/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/BrainWise-DEV/POSNext/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/BrainWise-DEV/POSNext/compare/v1.1.1...v1.2.0
[1.1.1]: https://github.com/BrainWise-DEV/POSNext/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/BrainWise-DEV/POSNext/compare/v1.0.2...v1.1.0
[1.0.2]: https://github.com/BrainWise-DEV/POSNext/compare/v1.0.1...v1.0.2
[1.0.1]: https://github.com/BrainWise-DEV/POSNext/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/BrainWise-DEV/POSNext/releases/tag/v1.0.0
