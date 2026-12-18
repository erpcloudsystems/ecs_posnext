<template>
	<Dialog
		v-model="show"
		:options="{ title: __('Invoice History'), size: '5xl' }"
	>
		<template #body-content>
			<div class="flex flex-col gap-4">
				<p v-if="!isAdministrator" class="text-xs text-gray-500 text-start">
					{{ __('Last {0} invoices of the open shift', [SHIFT_PAGE_SIZE]) }}
				</p>

				<!-- Filters -->
				<div class="flex items-center gap-2">
					<div class="flex-1">
						<Input
							v-model="searchTerm"
							type="text"
							:placeholder="__('Search by invoice number or customer...')"
							@input="searchInvoices"
						>
							<template #prefix>
								<svg class="h-4 w-4 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
									<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"/>
								</svg>
							</template>
						</Input>
					</div>
					<Button
						variant="subtle"
						@click="loadInvoices"
						:loading="activeResource.loading"
						:title="__('Refresh')"
					>
						<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
							<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/>
						</svg>
					</Button>
				</div>

				<!-- Invoices List -->
				<div v-if="activeResource.loading" class="text-center py-8">
					<div class="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-500 mx-auto"></div>
					<p class="mt-3 text-xs text-gray-500">{{ __('Loading invoices...') }}</p>
				</div>

				<div v-else-if="filteredInvoices.length === 0" class="text-center py-8">
					<svg class="mx-auto h-12 w-12 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
						<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
					</svg>
					<p class="mt-2 text-sm text-gray-500">{{ __('No invoices found') }}</p>
				</div>

				<div v-else class="flex flex-col gap-2 max-h-96 overflow-y-auto pe-2">
					<div
						v-for="invoice in filteredInvoices"
						:key="invoice.name"
						class="bg-white border border-gray-200 rounded-lg p-3 hover:shadow-md transition-all"
					>
						<div class="flex items-start justify-between gap-3">
							<!-- Invoice Info (Start Side) -->
							<div class="flex-1 min-w-0">
								<div class="flex items-center gap-2 mb-1 flex-wrap">
									<h4 class="text-sm font-semibold text-gray-900">
										{{ invoice.name }}
									</h4>
									<!-- Show Return badge (red) if it's a return invoice -->
									<span
										v-if="invoice.is_return"
										class="text-xs px-2 py-0.5 rounded-full font-medium bg-red-100 text-red-800"
									>
										{{ __('Return') }}
									</span>
									<!-- Otherwise show regular status badge -->
									<span
										v-else
										:class="[
											'text-xs px-2 py-0.5 rounded-full font-medium',
											getInvoiceStatusColor(invoice)
										]"
									>
										{{ __(invoice.status) }}
									</span>
									<span
										v-if="invoice.mode_of_payment"
										class="text-xs px-2 py-0.5 rounded-full font-medium bg-purple-100 text-purple-800"
									>
										{{ invoice.mode_of_payment }}
									</span>
								</div>
								<p class="text-xs text-gray-600 text-start">{{ invoice.customer_name }}</p>
								<p class="text-xs text-gray-500 text-start">{{ formatDateTime(invoice.posting_date, invoice.posting_time) }}</p>
							</div>

							<!-- Amount & Actions (End Side) -->
							<div class="flex-shrink-0 flex flex-col items-end">
								<p class="text-sm font-bold text-gray-900 text-end">
									{{ formatCurrency(invoice.grand_total) }}
								</p>
								<div class="flex items-center gap-1 mt-2">
									<button
										@click="viewInvoice(invoice)"
										class="p-1.5 hover:bg-blue-50 rounded transition-colors"
										:title="__('View Details')"
									>
										<svg class="w-4 h-4 text-blue-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
											<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"/>
											<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"/>
										</svg>
									</button>
									<!-- Print button hidden (kept for easy re-enable) -->
									<button
										v-show="false"
										@click="printInvoice(invoice)"
										class="p-1.5 hover:bg-green-50 rounded transition-colors"
										:title="__('Print')"
									>
										<svg class="w-4 h-4 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
											<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z"/>
										</svg>
									</button>
									<!-- Labelled rather than an icon: the correction cancels and
									     re-issues the invoice, so it should not be one unmarked
									     glyph among the harmless ones. -->
									<button
										v-if="canUpdatePaymentMode(invoice)"
										@click="openPaymentModeModal(invoice)"
										class="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-purple-600 text-white text-xs font-semibold hover:bg-purple-700 active:scale-[0.98] shadow-sm transition-all touch-manipulation"
										:title="__('Update Mode of Payment')"
									>
										<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
											<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 10h18M7 15h4m-7 4h16a2 2 0 002-2V7a2 2 0 00-2-2H4a2 2 0 00-2 2v10a2 2 0 002 2z"/>
										</svg>
										<span>{{ __('Update') }}</span>
									</button>
									<button
										v-if="canCreateReturn(invoice)"
										@click="openReturnModal(invoice)"
										class="p-1.5 hover:bg-orange-50 rounded transition-colors"
										:title="__('Create Return')"
									>
										<svg class="w-4 h-4 text-orange-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
											<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 10h10a8 8 0 018 8v2M3 10l6 6m-6-6l6-6"/>
										</svg>
									</button>
								</div>
							</div>
						</div>
					</div>
				</div>

				<!-- Load More (Administrator only) -->
				<div v-if="hasMore && !activeResource.loading" class="text-center">
					<Button variant="subtle" @click="loadMore">
						{{ __('Load More') }}
					</Button>
				</div>
			</div>
		</template>
		<template #actions>
			<Button variant="subtle" @click="show = false">
				{{ __('Close') }}
			</Button>
		</template>
	</Dialog>

	<!-- Return Invoice Dialog -->
	<ReturnInvoiceDialog
		v-model="showReturnDialog"
		:pos-profile="posProfile"
		:pos-opening-shift="posOpeningShift"
		:currency="currency"
		:preselected-invoice="selectedInvoiceForReturn"
		@return-created="handleReturnCreated"
	/>

	<!-- Update Mode of Payment Dialog -->
	<UpdatePaymentModeDialog
		v-model="showPaymentModeDialog"
		:invoice="selectedInvoiceForPaymentMode"
		:currency="currency"
		@payment-mode-updated="handlePaymentModeUpdated"
	/>
</template>

<script setup>
import { useToast } from "@/composables/useToast"
import { isAdministrator } from "@/data/session"
import { usePOSSettingsStore } from "@/stores/posSettings"
import { DEFAULT_CURRENCY, DEFAULT_LOCALE, formatCurrency as formatCurrencyUtil } from "@/utils/currency"
import { canUpdatePaymentMode, getInvoiceStatusColor } from "@/utils/invoice"
import { Button, Dialog, Input, createResource } from "frappe-ui"
import { computed, ref, watch } from "vue"
import ReturnInvoiceDialog from "./ReturnInvoiceDialog.vue"
import UpdatePaymentModeDialog from "./UpdatePaymentModeDialog.vue"

const { showError } = useToast()

const props = defineProps({
	modelValue: Boolean,
	posProfile: String,
	posOpeningShift: String,
	currency: {
		type: String,
		default: DEFAULT_CURRENCY,
	},
})

function formatCurrency(amount) {
	return formatCurrencyUtil(Number.parseFloat(amount || 0), props.currency)
}

const emit = defineEmits([
	"update:modelValue",
	"create-return",
	"view-invoice",
	"print-invoice",
	"return-created",
	"payment-mode-updated",
])

const show = ref(props.modelValue)
const invoices = ref([])
const searchTerm = ref("")

// Cashiers only see the last 10 invoices of the last open shift; the Administrator
// keeps the full, paginated history across shifts.
const SHIFT_PAGE_SIZE = 10
const FULL_PAGE_SIZE = 20
const pageSize = computed(() => (isAdministrator.value ? FULL_PAGE_SIZE : SHIFT_PAGE_SIZE))
const page = ref(0)
const hasMore = ref(false)

// Return dialog state
const showReturnDialog = ref(false)
const settingsStore = usePOSSettingsStore()
const selectedInvoiceForReturn = ref(null)

// Mode of payment correction state
const showPaymentModeDialog = ref(false)
const selectedInvoiceForPaymentMode = ref(null)

// Track if we're loading more (appending) vs fresh load (replacing)
const isLoadingMore = ref(false)

// Non-admin history: last 10 invoices of the last open shift, resolved on the
// server so a missing shift prop can never widen the query to every shift.
const shiftInvoicesResource = createResource({
	url: "ecs_posnext.api.shifts.get_shift_invoices",
	makeParams() {
		return {
			pos_profile: props.posProfile || null,
			pos_opening_shift: props.posOpeningShift || null,
			limit: SHIFT_PAGE_SIZE,
		}
	},
	auto: false,
	onSuccess(data) {
		invoices.value = (data?.invoices || []).map((inv) => ({
			...inv,
			items_count: 0,
		}))
		hasMore.value = false
		isLoadingMore.value = false
	},
	onError(error) {
		console.error("Error loading shift invoices:", error)
		showError(__("Failed to load invoices"))
		isLoadingMore.value = false
	},
})

// Administrator history does not come through the shift endpoint, so its
// payment labels are fetched in one batched request for the visible page.
const paymentModesResource = createResource({
	url: "ecs_posnext.api.invoices.get_invoice_payment_modes",
	auto: false,
	onSuccess(data) {
		invoices.value = invoices.value.map((invoice) => ({
			...invoice,
			mode_of_payment: data?.[invoice.name] ?? invoice.mode_of_payment ?? "",
		}))
	},
})

// Administrator history: full list across shifts, paginated
const invoicesResource = createResource({
	url: "frappe.client.get_list",
	makeParams() {
		return {
			doctype: "Sales Invoice",
			filters: {
				is_pos: 1,
				...(props.posProfile && { pos_profile: props.posProfile }),
			},
			fields: [
				"name",
				"customer",
				"customer_name",
				"posting_date",
				"posting_time",
				"grand_total",
				"status",
				"docstatus",
				"is_return",
			],
			order_by: "creation desc",
			start: page.value * pageSize.value,
			page_length: pageSize.value,
		}
	},
	auto: false,
	onSuccess(data) {
		if (data && Array.isArray(data)) {
			const newInvoices = data.map((inv) => ({
				...inv,
				items_count: 0,
			}))

			if (isLoadingMore.value) {
				// Append to existing list
				invoices.value = [...invoices.value, ...newInvoices]
			} else {
				// Replace the list
				invoices.value = newInvoices
			}

			hasMore.value = data.length === pageSize.value
			isLoadingMore.value = false
			paymentModesResource.fetch({
				invoice_names: JSON.stringify(newInvoices.map((invoice) => invoice.name)),
			})
		}
	},
	onError(error) {
		console.error("Error loading invoices:", error)
		showError(__("Failed to load invoices"))
		isLoadingMore.value = false
	},
})

// The resource backing the list depends on who is logged in
const activeResource = computed(() =>
	isAdministrator.value ? invoicesResource : shiftInvoicesResource,
)

watch(
	() => props.modelValue,
	(val) => {
		show.value = val
		if (val) {
			loadInvoices()
		}
	},
)

watch(show, (val) => {
	emit("update:modelValue", val)
})

// Clear selected invoice when return dialog closes
watch(showReturnDialog, (val) => {
	if (!val) {
		selectedInvoiceForReturn.value = null
	}
})

watch(showPaymentModeDialog, (val) => {
	if (!val) {
		selectedInvoiceForPaymentMode.value = null
	}
})

const filteredInvoices = computed(() => {
	if (!searchTerm.value) return invoices.value

	const term = searchTerm.value.toLowerCase()
	return invoices.value.filter(
		(inv) =>
			inv.name.toLowerCase().includes(term) ||
			inv.customer_name?.toLowerCase().includes(term),
	)
})

function loadInvoices() {
	if (isAdministrator.value && !props.posProfile) return

	// Reset to first page for fresh load
	page.value = 0
	isLoadingMore.value = false
	activeResource.value.reload()
}

function loadMore() {
	page.value++
	isLoadingMore.value = true
	invoicesResource.reload()
}

function searchInvoices() {
	// Debounced search - already filtered by computed property
}

function viewInvoice(invoice) {
	emit("view-invoice", invoice)
}

function printInvoice(invoice) {
	emit("print-invoice", invoice)
}

function canCreateReturn(invoice) {
	// Can create return if:
	// 1. Invoice is submitted (docstatus === 1)
	// 2. Not already a return invoice
	// 3. Status is not "Credit Note Issued" (already has a return)
	// 4. The site has not turned POS returns off (posnext_disable_returns hook)
	if (settingsStore.returnsDisabled) return false
	return invoice.docstatus === 1 && !invoice.is_return && invoice.status !== 'Credit Note Issued'
}

function openReturnModal(invoice) {
	selectedInvoiceForReturn.value = invoice
	showReturnDialog.value = true
}

function openPaymentModeModal(invoice) {
	selectedInvoiceForPaymentMode.value = invoice
	showPaymentModeDialog.value = true
}

function handlePaymentModeUpdated(result) {
	// The corrected sale is a new invoice, so the list has to be re-read
	loadInvoices()
	emit("payment-mode-updated", result)
}

function handleReturnCreated(returnInvoice) {
	// Refresh the invoice list to show updated statuses
	loadInvoices()
	// Emit the event to parent
	emit("return-created", returnInvoice)
}

function formatDateTime(date, time) {
	const dateStr = new Date(date).toLocaleDateString(DEFAULT_LOCALE, {
		month: "short",
		day: "numeric",
		year: "numeric",
	})
	if (time) {
		return `${dateStr} ${time}`
	}
	return dateStr
}
</script>
