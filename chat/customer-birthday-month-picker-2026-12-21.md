# Customer Birthday Month Picker - 2026-12-21

## Summary
In the POS create / edit customer dialog, the user wanted the birthday months shown as numbers with the Arabic month name under each one. A native `<select>` cannot show two lines per option, so the Month dropdown became a button that opens a grid of the 12 months.

## Changes Made

### `POS/src/components/sale/CreateCustomerDialog.vue`
- **Template:** the Month `<select>` is replaced by a button plus a popover grid (4 columns × 3 rows). Each cell shows the month number (`01` to `12`) in bold with the Arabic name under it; the selected month is highlighted. The button shows the chosen month the same way, or "Month" when none is picked.
- **Script:** `MONTHS` now holds the Arabic names (يناير … ديسمبر) instead of translated English names, so they are Arabic whatever the UI language. New `showMonthPicker`, `monthPickerRef`, `selectedMonth` and `selectMonth`.
- **Closing:** the grid closes on a pick, on Escape, on a click outside it (added to the existing `handleClickOutside`), and in `resetForm`.
- **Unchanged:** the Day dropdown, the `DD-MM` value on `Customer.custom_birthday`, and the 29/30/31-day clamp when the month changes.

## Decisions / Notes
- The grid opens from the button's end edge (`end-0`), so it grows into the dialog in both RTL and LTR.
- There is no "empty month" entry any more. A birthday is cleared by setting the Day back to empty, which already saves no birthday.
- `biome check` reports three `noAssignInExpressions` errors and a formatting note in this file. They were there before this change.

## Files Modified
- `POS/src/components/sale/CreateCustomerDialog.vue`
- Built bundle: `ecs_posnext/public/pos/*` and `ecs_posnext/www/pos.html`

## Verification
- `yarn build` (`npm run build`) passes; the new bundle contains the Arabic month names and every Tailwind class the picker uses.
- Not yet tried by hand in the POS.
