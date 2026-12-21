# Multiple Payment (part card, part cash) - 2026-12-14

## Summary
Customers who pay part of an invoice by card and the rest in cash had no straightforward way through the POS. Added a **Multiple Payment** button to the Payment Method list. It opens a popup where the cashier types how much goes on each method; confirming records one payment per method, and the Sales Invoice gets one payments row each.

## Changes Made

### `POS/src/components/sale/PaymentDialog.vue`
- **Button**: at the end of the method list (after Credit Balance), styled like the method buttons. Shown when at least two non-wallet methods exist, disabled while the total is 0 or a sale is submitting, and highlighted purple while the payments span more than one method.
- **Popup**: a nested frappe-ui `Dialog`, which reka-ui stacks correctly over the payment dialog; in One Page mode there is no outer dialog. It shows the grand total, one number field per method, and a status line: Remaining, over the total, negative amount, or the amounts match.
- **Pre-fill**: each field starts at what is already on that method. In One Page mode the default method holds the whole total, so typing the card part leaves the rest on cash. The cursor lands on the first non-cash field, because the usual request is "this much on the card".
- **Auto-fill**: with exactly two methods, typing one amount sets the other to `total − typed` (floored at 0). With more methods the remainder is shown and the cashier places it.
- **Confirm**: requires `sum == total` and no negative amount. It replaces `paymentEntries` with one entry per positive amount (`auto_filled: false`) and clears `lastSelectedMethod`, the Amount field and the numpad.
- **Numpad keyboard**: `isEnabled` is now `modelValue && !showSplitPayment`. Without this, Enter on the popup's buttons reached the window keydown handler first and could complete the sale with the old payment.
- `initPaymentState` closes the popup.
- `Button` is now imported from frappe-ui.

### `ecs_posnext/translations/ar.csv`
Six new strings. The button reads **دفع متعدد**. It uses the new source string "Multiple Payment" because "Split Payment" already maps to "تقسيم الدفع".

## Decisions
- **Exact total only.** The popup does not record cash change: a card cannot give change, and a short split would leave the invoice part-unpaid. If the customer hands over more cash than their cash share, the cashier gives change as usual outside the system.
- **Entries set directly.** `addCustomPayment` was bypassed because in exact amount mode it rejects a card amount below the remaining total, which is exactly the first leg of a split. The resulting state still passes `isExactAmountValid`.
- **Cash typed, not auto-filled.** If a discount is applied after the split, `isReducibleEntry` takes it off the card row and leaves the cash that was handed over.
- **Amount field kept.** The 25/11 "Amount, then tap a method" field stays as it is; the user asked for the popup as a separate feature. This build is the first to ship that field.
- **No server change.** `_reapply_payment_amounts` already keeps one row per mode. `create_journal_entry` (ecs_heshamrabea) charges the CIB commission on the Visa row's amount only, and closing shifts total per mode.
- **Update Mode of Payment** still works on a split invoice, but it re-issues the invoice with a single mode, so it cannot turn one split into another.

## Files Modified
- `POS/src/components/sale/PaymentDialog.vue`
- `ecs_posnext/translations/ar.csv`
- Built bundle: `ecs_posnext/public/pos/*` and `ecs_posnext/www/pos.html`

## Verification
- `yarn build` passes, and the new strings are in the emitted `POSSale` chunk.
- `biome lint` is clean on `PaymentDialog.vue`. `biome check` reports the same formatting error as the `HEAD` version.
- After `frappe.translate.clear_cache`, the server returns the new Arabic strings.
- Not yet tried by hand on a till: a real card+cash sale still needs to be rung up.
- The POS caches translations in IndexedDB for 24h, so a till that loaded them recently shows "Multiple Payment" in English until the cache expires or the language is switched.
