import { useBootstrapStore } from "@/stores/bootstrap"

// The receipt every POS screen prints is the one set on the POS Profile
// (same as printInvoice.js). With no open shift there is no profile yet, so the server says which
// receipt is in use; POS Next Receipt only when no profile has one.
const FALLBACK_SALES_PRINT_FORMAT = "POS Next Receipt"

export function getSalesPrintFormat() {
  try {
    const store = useBootstrapStore()
    return (
      store.getPreloadedPOSProfile()?.print_format ||
      store.getReceiptFormat() ||
      FALLBACK_SALES_PRINT_FORMAT
    )
  } catch {
    return FALLBACK_SALES_PRINT_FORMAT
  }
}
