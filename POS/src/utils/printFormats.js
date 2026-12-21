import { useBootstrapStore } from "@/stores/bootstrap"

// The receipt every POS screen prints is the one set on the POS Profile
// (same as printInvoice.js); POS Next Receipt only when the profile has none.
const FALLBACK_SALES_PRINT_FORMAT = "POS Next Receipt"

export function getSalesPrintFormat() {
  try {
    return useBootstrapStore().getPreloadedPOSProfile()?.print_format || FALLBACK_SALES_PRINT_FORMAT
  } catch {
    return FALLBACK_SALES_PRINT_FORMAT
  }
}
