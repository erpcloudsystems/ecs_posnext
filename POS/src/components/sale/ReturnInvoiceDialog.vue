<template>
	<Dialog
		v-model="showDialog"
		:options="{ title: __('Create Return Invoice'), size: '5xl' }"
	>
		<template #body-content>
			<div class="flex flex-col gap-4">
				<!-- Offline Mode Warning -->
				<div v-if="isOffline" class="bg-amber-50 border border-amber-200 rounded-lg p-4 flex items-start gap-3">
					<div class="flex-shrink-0 w-10 h-10 rounded-full bg-amber-100 flex items-center justify-center">
						<FeatherIcon name="wifi-off" class="w-5 h-5 text-amber-600" />
					</div>
					<div class="flex-1 min-w-0 text-start">
						<h4 class="text-sm font-bold text-amber-900">{{ __('Offline Mode') }}</h4>
						<p class="text-xs text-amber-700 mt-1">
							{{ __('Return invoices cannot be processed while offline. Please connect to the internet to search for invoices and create returns.') }}
						</p>
					</div>
				</div>

				<!-- Recent Invoices List -->
				<div>
					<label class="block text-sm text-start font-medium text-gray-700 mb-3">
						{{ __('Select Invoice to Return') }}
					</label>

					<!-- Smart Search Input with Autocomplete -->
					<div class="mb-3 flex gap-2">
						<div class="flex-1 relative">
							<div class="relative">
								<FeatherIcon name="search" class="absolute start-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400 pointer-events-none" />
								<input
									ref="invoiceSearchInput"
									v-model="invoiceListFilter"
									type="text"
									:placeholder="isOffline ? __('Search unavailable offline') : __('Search by invoice, customer, or mobile...')"
									:disabled="isOffline"
									:class="[
										'w-full ps-10 pe-10 py-2 border rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500',
										isOffline ? 'bg-gray-100 border-gray-200 text-gray-400 cursor-not-allowed' : 'border-gray-300'
									]"
									@input="onSearchInput"
									@keydown.down.prevent="navigateSuggestion(1)"
									@keydown.up.prevent="navigateSuggestion(-1)"
									@keydown.enter.prevent="selectSuggestionOrSearch"
									@keydown.escape="closeSuggestions"
									@focus="showSuggestionsOnFocus"
									@blur="onSearchBlur"
									autocomplete="off"
								/>
								<button
									v-if="invoiceListFilter"
									@mousedown.prevent="clearSearch"
									class="absolute end-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
								>
									<FeatherIcon name="x" class="w-4 h-4" />
								</button>
							</div>

							<!-- Autocomplete Suggestions Dropdown -->
							<div
								v-if="showSuggestions && (searchSuggestions.length > 0 || searchInvoiceByNumberResource.loading)"
								class="absolute z-50 w-full mt-1 bg-white border border-gray-200 rounded-lg shadow-lg max-h-64 overflow-y-auto"
							>
								<!-- Loading indicator for server search -->
								<div v-if="searchInvoiceByNumberResource.loading" class="px-3 py-2 flex items-center gap-2 text-blue-600 bg-blue-50">
									<FeatherIcon name="loader" class="w-4 h-4 animate-spin" />
									<span class="text-sm font-medium">{{ __('Searching database...') }}</span>
								</div>
								<!-- Suggestion list -->
								<div
									v-for="(suggestion, index) in searchSuggestions"
									:key="suggestion.name"
									@mousedown.prevent="selectSuggestion(suggestion)"
									:class="[
										'px-3 py-2 cursor-pointer transition-colors border-b border-gray-100 last:border-b-0',
										index === selectedSuggestionIndex ? 'bg-blue-50' : 'hover:bg-gray-50'
									]"
								>
									<div class="flex items-center justify-between">
										<div class="flex-1 min-w-0">
											<div class="flex items-center gap-2">
												<span class="text-sm font-medium text-gray-900" v-html="highlightSearchMatch(suggestion.name, invoiceListFilter)"></span>
												<span :class="['px-1.5 py-0.5 text-xs font-medium rounded', getInvoiceStatusColor(suggestion)]">
													{{ __(suggestion.status) }}
												</span>
											</div>
											<p class="text-xs text-gray-500 truncate">
												<span v-html="highlightSearchMatch(suggestion.customer_name, invoiceListFilter)"></span>
												<span v-if="suggestion.contact_mobile" class="text-gray-400"> • <span v-html="highlightSearchMatch(suggestion.contact_mobile, invoiceListFilter)"></span></span>
											</p>
										</div>
										<div class="text-end ms-2">
											<p class="text-sm font-medium text-gray-900">{{ formatCurrency(suggestion.grand_total) }}</p>
											<p class="text-xs text-gray-400">{{ formatDate(suggestion.posting_date) }}</p>
										</div>
									</div>
								</div>
							</div>
						</div>
						<Button
							variant="subtle"
							@click="loadInvoicesResource.reload()"
							:loading="loadInvoicesResource.loading"
							:disabled="isOffline"
							:title="isOffline ? __('Refresh unavailable offline') : __('Refresh')"
						>
							<FeatherIcon name="refresh-cw" class="w-4 h-4" />
						</Button>
					</div>

					<!-- Loading State - Skeleton Loader -->
					<div v-if="loadInvoicesResource.loading" class="flex flex-col gap-2 pe-2">
						<div v-for="i in 4" :key="i" class="skeleton-card bg-white border border-gray-200 rounded-lg p-3">
							<div class="flex items-start gap-3">
								<!-- Avatar skeleton -->
								<div class="skeleton-pulse w-10 h-10 rounded-full bg-gray-200 flex-shrink-0"></div>
								<!-- Content skeleton -->
								<div class="flex-1 min-w-0">
									<div class="flex items-center gap-2 mb-2">
										<div class="skeleton-pulse h-4 w-32 bg-gray-200 rounded"></div>
										<div class="skeleton-pulse h-5 w-16 bg-gray-200 rounded-full"></div>
									</div>
									<div class="skeleton-pulse h-3 w-24 bg-gray-200 rounded mb-1"></div>
									<div class="skeleton-pulse h-3 w-20 bg-gray-200 rounded"></div>
								</div>
								<!-- Amount skeleton -->
								<div class="skeleton-pulse h-5 w-16 bg-gray-200 rounded flex-shrink-0"></div>
							</div>
						</div>
					</div>

					<!-- Invoice List -->
					<div v-else class="max-h-96 overflow-y-auto flex flex-col gap-2 pe-2">
						<div
							v-for="invoice in filteredInvoiceList"
							:key="invoice.name"
							@click="openReturnModal(invoice)"
							class="bg-white border border-gray-200 rounded-lg p-3 hover:border-blue-400 hover:bg-blue-50/30 cursor-pointer transition-all"
						>
							<div class="flex items-start justify-between gap-3">
								<!-- Invoice Info (Start Side) -->
								<div class="flex-1 min-w-0">
									<div class="flex items-center gap-2 flex-wrap">
										<h4 class="text-sm font-bold text-gray-900">{{ invoice.name }}</h4>
										<span :class="['px-2 py-0.5 text-xs font-semibold rounded-full whitespace-nowrap', getInvoiceStatusColor(invoice)]">
											{{ __(invoice.status) }}
										</span>
									</div>
									<p class="text-xs text-gray-600 mt-1 text-start">
										{{ invoice.customer_name }}
										<span v-if="invoice.contact_mobile" class="text-gray-400"> • {{ invoice.contact_mobile }}</span>
									</p>
									<p class="text-xs text-gray-500 text-start">{{ formatDate(invoice.posting_date) }}</p>
								</div>
								<!-- Amount (End Side) -->
								<div class="text-end flex-shrink-0">
									<p class="text-sm font-bold text-gray-900">{{ formatCurrency(invoice.grand_total) }}</p>
								</div>
							</div>
						</div>
						<!-- Searching Indicator -->
						<div v-if="searchInvoiceByNumberResource.loading && filteredInvoiceList.length === 0" class="text-center py-12">
							<div class="w-16 h-16 bg-blue-50 rounded-full flex items-center justify-center mx-auto mb-4">
								<FeatherIcon name="loader" class="w-8 h-8 text-blue-500 animate-spin" />
							</div>
							<p class="text-sm font-medium text-gray-900 mb-1">{{ __('Searching...') }}</p>
							<p class="text-xs text-gray-500">{{ __('Looking for invoice in database') }}</p>
						</div>
						<!-- Enhanced Empty State -->
						<div v-else-if="!loadInvoicesResource.loading && filteredInvoiceList.length === 0" class="text-center py-12">
							<!-- Offline Empty State -->
							<template v-if="isOffline">
								<div class="w-16 h-16 bg-amber-100 rounded-full flex items-center justify-center mx-auto mb-4">
									<FeatherIcon name="wifi-off" class="w-8 h-8 text-amber-500" />
								</div>
								<p class="text-sm font-medium text-gray-900 mb-1 text-center">{{ __('No connection') }}</p>
								<p class="text-xs text-gray-500 text-center">{{ __('Connect to the internet to load invoices') }}</p>
							</template>
							<!-- Online Empty State -->
							<template v-else>
								<div class="w-16 h-16 bg-gray-100 rounded-full flex items-center justify-center mx-auto mb-4">
									<FeatherIcon name="file-text" class="w-8 h-8 text-gray-400" />
								</div>
								<p class="text-sm font-medium text-gray-900 mb-1 text-center">{{ __('No invoices found') }}</p>
								<p class="text-xs text-gray-500 text-center">{{ __('Try a different search term or check the invoice number') }}</p>
							</template>
						</div>
					</div>
				</div>
			</div>
		</template>
		<template #actions>
			<Button variant="subtle" @click="showDialog = false">
				{{ __('Close') }}
			</Button>
		</template>
	</Dialog>

	<!-- Return screen: what comes back, where it goes, why, one button with the amount.
	     The order and its additions are one list; each invoice still gets its own return. -->
	<Dialog
		v-model="returnModal.visible"
		:options="{ title: orderTitle, size: 'xl' }"
	>
		<template #body-content>
			<p v-if="loadingOrder" class="py-10 text-center text-sm text-gray-500">{{ __('Loading the order...') }}</p>
			<div v-else-if="groups.length" class="flex flex-col gap-4 text-start">
				<!-- 1. What comes back -->
				<div>
					<div class="flex items-center justify-between mb-1">
						<span class="text-sm text-gray-600">{{ groups[0].customer_name }}</span>
						<Button size="sm" variant="subtle" @click="toggleSelectAll">
							{{ allSelected ? __('Clear All') : __('Select All') }}
						</Button>
					</div>
					<template v-for="group in groups" :key="group.name">
						<div v-for="item in group.items" :key="item.name" class="border-b border-gray-100">
						<div class="flex items-center gap-3 py-2.5">
							<label class="flex items-center gap-3 flex-1 min-w-0 cursor-pointer">
								<input
									type="checkbox"
									v-model="item.selected"
									class="h-6 w-6 flex-shrink-0 rounded border-gray-300 text-blue-600 focus:ring-blue-500 cursor-pointer"
								/>
								<span class="min-w-0">
									<span class="block text-base font-semibold text-gray-900">
										{{ item.item_name }}
										<span v-if="group.is_addition" class="text-xs font-normal text-gray-500">{{ __('Addition') }}</span>
									</span>
									<span class="block text-sm text-gray-500">{{ formatCurrency(lineTotal(item)) }}</span>
								</span>
							</label>
							<div v-if="item.quantity > 1 && item.selected" class="flex items-center gap-1 flex-shrink-0">
								<button type="button" :aria-label="__('Less')" :disabled="item.return_qty <= 1" @click="changeQuantity(item, -1)" class="w-9 h-9 rounded-lg border border-gray-300 bg-white text-lg font-bold text-gray-700 disabled:opacity-40">−</button>
								<span class="min-w-[3rem] text-center text-sm font-bold text-gray-900" dir="ltr">{{ item.return_qty }} / {{ item.quantity }}</span>
								<button type="button" :aria-label="__('More')" :disabled="item.return_qty >= item.quantity" @click="changeQuantity(item, 1)" class="w-9 h-9 rounded-lg border border-gray-300 bg-white text-lg font-bold text-gray-700 disabled:opacity-40">+</button>
							</div>
							<button
								v-if="item.selected && handling !== 'loaded'"
								type="button"
								@click="toggleDestination(group, item)"
								class="flex-shrink-0 px-3 py-2 rounded-lg border text-xs font-bold"
								:class="isMixed(item) ? 'border-gray-400 bg-gray-50 text-gray-800' : destinationClass(destinationOf(item))"
							>{{ isMixed(item) ? __('Mixed') : destinationLabel(destinationOf(item)) }}</button>
						</div>
						<!-- A meal: each content can go its own way (the drink back to stock, the food wasted) -->
						<div v-if="item.selected && handling !== 'loaded' && item.contents.length" class="ps-9 pb-2.5">
							<button type="button" :aria-expanded="showsContents(item)" @click="item.open = !showsContents(item)" class="text-sm font-semibold text-blue-700">
								{{ showsContents(item) ? __('Hide the contents') : __('Choose for each content ({0})', [item.contents.length]) }}
							</button>
							<div v-if="showsContents(item)" class="mt-1">
								<div v-for="content in item.contents" :key="content.index" class="flex items-center justify-between gap-3 py-1">
									<span class="text-sm text-gray-900">{{ content.item_name }}<template v-if="content.quantity > 1"> × {{ content.quantity }}</template></span>
									<button
										type="button"
										@click="content.destination = contentDestination(item, content) === 'stock' ? 'wastage' : 'stock'"
										class="flex-shrink-0 px-3 py-1.5 rounded-lg border text-xs font-bold"
										:class="destinationClass(contentDestination(item, content))"
									>{{ destinationLabel(contentDestination(item, content)) }}</button>
								</div>
							</div>
						</div>
						</div>
						<label v-if="canRefundFee(group) && selectedOf(group).length" class="flex items-center gap-3 py-2.5 border-b border-gray-100 cursor-pointer">
							<input type="checkbox" v-model="group.refund_fee" class="h-6 w-6 flex-shrink-0 rounded border-gray-300 text-blue-600 focus:ring-blue-500 cursor-pointer" />
							<span class="text-base text-gray-900">{{ __('Refund delivery fee') }} ({{ formatCurrency(group.fee.amount) }})</span>
						</label>
						<p v-if="feeCancelled(group)" class="py-2 text-sm text-amber-800">
							{{ __('The delivery fee was not paid. It is cancelled when the whole order is returned.') }} ({{ formatCurrency(group.fee.amount) }})
						</p>
					</template>
				</div>

				<!-- 2. Where it goes -->
				<div>
					<p class="text-sm font-medium text-gray-700 mb-2">{{ __('Where do the items go?') }}</p>
					<div class="grid grid-cols-3 gap-2">
						<button
							v-for="opt in handlingOptions"
							:key="opt.value"
							type="button"
							:aria-pressed="handling === opt.value"
							@click="setHandling(opt.value)"
							class="min-h-[48px] px-2 rounded-xl border-2 text-sm font-bold"
							:class="handling === opt.value ? opt.activeClass : 'border-gray-200 bg-white text-gray-700'"
						>{{ opt.label }}</button>
					</div>
					<div v-if="handling === 'loaded'" class="relative mt-2">
						<input
							v-model="handlingEmployeeSearch"
							type="text"
							:placeholder="__('Search employee...')"
							class="w-full px-3 py-2.5 border rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none"
							:class="handlingEmployee ? 'border-green-400' : 'border-gray-300'"
							@input="searchHandlingEmployees"
						/>
						<div v-if="handlingEmployees.length" class="absolute z-[60] left-0 right-0 mt-1 bg-white border border-gray-200 rounded-lg shadow-xl max-h-48 overflow-auto">
							<button
								v-for="emp in handlingEmployees"
								:key="emp.value"
								type="button"
								@click="handlingEmployee = emp.value; handlingEmployeeSearch = emp.description || emp.value; handlingEmployees = []"
								class="w-full text-start px-3 py-2 text-sm hover:bg-blue-50 border-b border-gray-50 last:border-0"
							>
								<span class="font-medium text-gray-900">{{ emp.description || emp.value }}</span>
								<span class="text-xs text-gray-400 ms-2">{{ emp.value }}</span>
							</button>
						</div>
					</div>
				</div>

				<!-- 3. Why -->
				<div>
					<p class="text-sm font-medium text-gray-700 mb-2">{{ __('Return Reason') }}</p>
					<div class="grid grid-cols-2 gap-2">
						<button
							v-for="opt in reasonOptions"
							:key="opt.reason"
							type="button"
							:aria-pressed="returnReasonType === opt.reason"
							@click="returnReasonType = opt.reason"
							class="min-h-[48px] px-2 rounded-xl border-2 text-sm font-bold"
							:class="returnReasonType === opt.reason ? 'border-blue-500 bg-blue-50 text-blue-800' : 'border-gray-200 bg-white text-gray-700'"
						>{{ opt.label }}</button>
					</div>
					<input
						v-model="returnReasonDetails"
						type="text"
						:aria-label="__('Explain the reason (required)...')"
						:placeholder="__('Explain the reason (required)...')"
						class="mt-2 w-full px-3 py-2.5 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
					/>
				</div>

				<!-- 4. The money: worked out, never typed -->
				<div v-if="hasSelection" class="text-sm text-gray-700">
					<p v-if="refundableTotal <= 0">{{ __('The order is not paid, so nothing is refunded.') }}</p>
					<template v-else>
						<div class="flex items-center justify-between gap-3">
							<span>{{ __('Refund to the customer:') }} <b>{{ refundSummary }}</b></span>
							<button type="button" :aria-expanded="showRefundOptions" @click="showRefundOptions = !showRefundOptions" class="flex-shrink-0 px-3 py-1.5 rounded-lg border border-gray-300 text-xs font-bold text-gray-700">{{ __('Change') }}</button>
						</div>
						<select
							v-if="showRefundOptions"
							v-model="refundMethod"
							:aria-label="__('Refund to the customer:')"
							:style="paymentSelectStyle"
							class="payment-select mt-2 w-full py-2.5 ps-3 pe-10 border border-gray-300 rounded-lg text-sm bg-white appearance-none"
						>
							<option value="same">{{ __('The way it was paid') }}</option>
							<option v-for="method in paymentMethods" :key="method.mode_of_payment" :value="method.mode_of_payment">{{ method.mode_of_payment }}</option>
							<option value="credit">{{ __('Customer credit') }}</option>
						</select>
						<p v-if="refundableTotal < returnTotal - 0.009" class="mt-1 text-amber-800">
							{{ __('Items returned: {0}. Only the paid part is refunded.', [formatCurrency(returnTotal)]) }}
						</p>
					</template>
				</div>
			</div>
		</template>
		<template #actions>
			<div class="flex flex-col w-full gap-2">
				<p aria-live="polite" class="min-h-[1.25rem] text-sm font-semibold text-red-600 text-start">{{ submitError }}</p>
				<button
					type="button"
					:disabled="loadingOrder || isSubmitting"
					@click="handleCreateReturn"
					class="w-full min-h-[52px] rounded-xl bg-red-600 hover:bg-red-700 text-white text-lg font-bold disabled:opacity-50"
				>{{ isSubmitting ? __('Returning...') : submitLabel }}</button>
			</div>
		</template>
	</Dialog>

	<!-- Error Dialog -->
	<Dialog
		v-model="errorDialog.visible"
		:options="{ title: errorDialog.title, size: 'sm' }"
	>
		<template #body-content>
			<div class="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 px-4 py-3">
				<FeatherIcon name="alert-triangle" class="h-5 w-5 flex-shrink-0 text-red-600" />
				<div>
					<p class="text-sm font-semibold text-red-700">{{ errorDialog.title }}</p>
					<p class="mt-1 text-sm text-red-600 whitespace-pre-line" v-html="sanitizeHtml(errorDialog.message)"></p>
				</div>
			</div>
		</template>
		<template #actions>
			<div class="flex justify-end w-full">
				<Button variant="solid" theme="red" @click="closeErrorDialog">{{ __('OK') }}</Button>
			</div>
		</template>
	</Dialog>

	<!-- Return Period Expired Dialog -->
	<Dialog
		v-model="returnExpiredDialog.visible"
		:options="{ title: __('Return Period Expired'), size: 'md' }"
	>
		<template #body-content>
			<div class="flex flex-col items-center text-center py-4">
				<!-- Clock/Calendar Icon -->
				<div class="w-16 h-16 rounded-full bg-orange-100 flex items-center justify-center mb-4">
					<FeatherIcon name="clock" class="w-8 h-8 text-orange-600" />
				</div>

				<!-- Invoice Number -->
				<h3 class="text-lg font-bold text-gray-900 mb-2">{{ returnExpiredDialog.invoiceName }}</h3>

				<!-- Main Message -->
				<p class="text-gray-600 mb-4">
					{{ __('This invoice cannot be returned because the return period has expired.') }}
				</p>

				<!-- Details Box -->
				<div class="w-full bg-gray-50 rounded-lg p-4 space-y-2">
					<div class="flex justify-between text-sm">
						<span class="text-start text-gray-500">{{ __('Invoice Date') }}</span>
						<span class="text-end font-medium text-gray-900">{{ returnExpiredDialog.invoiceDate }}</span>
					</div>
					<div class="flex justify-between text-sm">
						<span class="text-start text-gray-500">{{ __('Days Since Purchase') }}</span>
						<span class="text-end font-medium text-red-600">{{ returnExpiredDialog.daysSince }} {{ __('days') }}</span>
					</div>
					<div class="flex justify-between text-sm">
						<span class="text-start text-gray-500">{{ __('Return Allowed Within') }}</span>
						<span class="text-end font-medium text-gray-900">{{ returnExpiredDialog.allowedDays }} {{ __('days') }}</span>
					</div>
				</div>

				<!-- Help Text -->
				<p class="text-xs text-gray-500 mt-4">
					{{ __('Please contact your manager if you need to process this return.') }}
				</p>
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import { useOffline } from "@/composables/useOffline"
import { useToast } from "@/composables/useToast"
import { getPaymentIcon } from "@/utils/payment"
import {
	DEFAULT_CURRENCY,
	DEFAULT_LOCALE,
	formatCurrency as formatCurrencyUtil,
	roundCurrency,
} from "@/utils/currency"
import { getInvoiceStatusColor } from "@/utils/invoice"
import { fetchReturnReasons, returnReasonLabel } from "@/utils/returnReasons"
import { pickServerMessage } from "@/utils/errorHandler"
import { sanitizeHtml } from "@/utils/sanitizeHtml"
import { Button, Dialog, FeatherIcon, call, createResource } from "frappe-ui"
import { computed, onMounted, onUnmounted, reactive, ref, watch } from "vue"

const { showSuccess, showError, showWarning } = useToast()
const { isOffline } = useOffline()

// ============================================
// Constants (hoisted for performance)
// ============================================
const INVOICE_PATTERN = /^(ACC-SINV|SINV|SI|INV|ACC)/i
const INVOICE_FORMAT_PATTERN = /^\d{4,}$/
const DATE_FORMAT_OPTIONS = { year: "numeric", month: "short", day: "numeric" }
const MAX_SUGGESTIONS = 8
const SEARCH_DEBOUNCE_MS = 300
const MIN_SEARCH_LENGTH = 2
const MIN_SERVER_SEARCH_LENGTH = 4

const props = defineProps({
	modelValue: Boolean,
	posProfile: String,
	posOpeningShift: String,
	currency: { type: String, default: DEFAULT_CURRENCY },
	preselectedInvoice: { type: Object, default: null },
	// Who is making the return — "User" (cashier / All Orders) or "Call Center" — used
	// for the KDS returned-order alarm label.
	returnSource: { type: String, default: "User" },
	// Manager whose password approved this return (All Orders cancel flow) — saved on
	// the return as custom_cancelled_by_manager for the audit trail.
	approvedManager: { type: String, default: null },
	// Handling to start with (e.g. the branch's choice on a return request): stock | wastage
	defaultHandling: { type: String, default: null },
	// Reason from a return request (approval keeps the branch's reason)
	defaultReasonType: { type: String, default: null },
	defaultReasonDetails: { type: String, default: null },
	// Send what was prepared to the Call Center as a request, never make the return here
	requestOnly: { type: Boolean, default: false },
	// The Delivery Return Request being approved: the return and the approval are one step
	returnRequest: { type: String, default: null },
})

const emit = defineEmits(["update:modelValue", "return-created", "request-sent"])

// Computed getter/setter for v-model pattern (per codebase standard)
const showDialog = computed({
	get: () => props.modelValue,
	set: (val) => emit("update:modelValue", val),
})

// State
// The invoices of the order that still have something to return: the original, then its
// additions. One list on the screen, but each one is returned on its own invoice.
const groups = ref([])
const loadingOrder = ref(false)
let loadRequest = 0
// Last {invoice, data} payload built by the return resource — reused to send the return
// to branch-manager approval when the KDS grace window has passed.
let lastReturnParams = null
// Return reason in two mandatory steps: a type from the POS Return Reason list, then the
// explanation. The server checks the same list for return requests.
const returnReasons = ref([])
const returnReasonType = ref("")
const returnReasonDetails = ref("")
const returnReason = computed(() =>
	returnReasonType.value && returnReasonDetails.value.trim()
		? `${returnReasonType.value}: ${returnReasonDetails.value.trim()}`
		: "",
)
const reasonOptions = computed(() => {
	const rows = [...returnReasons.value]
	// A request keeps the reason it was made with, even if it was switched off since
	if (props.defaultReasonType && !rows.some((r) => r.reason === props.defaultReasonType)) {
		rows.push({ reason: props.defaultReasonType })
	}
	return rows.map((r) => ({ reason: r.reason, label: returnReasonLabel(r) }))
})
// What happens to the returned items' stock. One choice for the whole return; an item can
// differ (item.destination). Wastage first: cooked food rarely goes back to the shelf.
const handling = ref("wastage")
const handlingEmployee = ref(null)
const handlingEmployeeSearch = ref("")
const handlingEmployees = ref([])
const handlingOptions = [
	{ value: "wastage", label: __("Wastage"), activeClass: "border-amber-500 bg-amber-50 text-amber-800" },
	{ value: "stock", label: __("Back to Stock"), activeClass: "border-blue-500 bg-blue-50 text-blue-800" },
	{ value: "loaded", label: __("Charge to Employee"), activeClass: "border-red-500 bg-red-50 text-red-800" },
]

async function searchHandlingEmployees() {
	handlingEmployee.value = null
	const txt = (handlingEmployeeSearch.value || "").trim()
	if (txt.length < 2) {
		handlingEmployees.value = []
		return
	}
	try {
		handlingEmployees.value = (await call("frappe.desk.search.search_link", {
			txt, doctype: "Employee", ignore_user_permissions: 0,
			reference_doctype: "Sales Invoice", filters: JSON.stringify({ status: "Active" }), page_length: 20,
		})) || []
	} catch {
		handlingEmployees.value = []
	}
}
const paymentMethods = ref([])
// same = back the way each invoice was paid | a mode of payment | credit = customer credit
const refundMethod = ref("same")
const showRefundOptions = ref(false)
const invoiceList = ref([])
const invoiceListFilter = ref("")
const submitError = ref("")
const isSubmitting = ref(false)

// Autocomplete state
const invoiceSearchInput = ref(null)
const showSuggestions = ref(false)
const selectedSuggestionIndex = ref(-1)

// UI state
const errorDialog = reactive({
	visible: false,
	title: __("Validation Error"),
	message: "",
})
const returnModal = reactive({ visible: false })
const returnExpiredDialog = reactive({
	visible: false,
	invoiceName: "",
	invoiceDate: "",
	daysSince: 0,
	allowedDays: 0,
})

// Resource for loading recent invoices (only those with items available for return)
const loadInvoicesResource = createResource({
	url: "ecs_posnext.api.invoices.get_returnable_invoices",
	makeParams() {
		return {
			limit: 50,
			pos_profile: props.posProfile,
		}
	},
	auto: false,
	onSuccess(data) {
		if (data) {
			invoiceList.value = data
		}
	},
	onError(error) {
		console.error("Error loading invoices:", error)
		showError(__("Failed to load recent invoices"))
	},
})

// Resource for searching a specific invoice by number (searches entire database)
const searchInvoiceByNumberResource = createResource({
	url: "ecs_posnext.api.invoices.search_invoice_by_number",
	auto: false,
	onSuccess(data) {
		if (data && data.length > 0) {
			// Merge search results with existing invoice list, avoiding duplicates
			const existingNames = new Set(invoiceList.value.map((inv) => inv.name))
			const newInvoices = data.filter((inv) => !existingNames.has(inv.name))
			if (newInvoices.length > 0) {
				// Add to the beginning of the list so they appear first
				invoiceList.value = [...newInvoices, ...invoiceList.value]
			}
		}
	},
	onError(error) {
		console.error("Error searching invoice:", error)
	},
})

// Resource for loading payment methods from POS Profile
const loadPaymentMethodsResource = createResource({
	url: "frappe.client.get",
	makeParams() {
		return {
			doctype: "POS Profile",
			name: props.posProfile,
			fields: JSON.stringify(["name", "payments"]),
		}
	},
	auto: false,
	onSuccess(data) {
		if (data && data.payments) {
			paymentMethods.value = data.payments
		}
	},
	onError(error) {
		console.error("Error loading payment methods:", error)
	},
})

// Load the order: every invoice of it that still has something to return, each prepared by
// ERPNext's make_sales_return() (taxes and sales team copied from its own invoice).
async function loadOrder(invoiceName) {
	const request = ++loadRequest
	submitError.value = ""
	groups.value = []
	loadingOrder.value = true
	returnModal.visible = true
	try {
		const chain = (await call("ecs_posnext.api.order_chain.get_order_chain_for_return", { invoice: invoiceName })) || []
		const open = chain.length ? chain.filter((inv) => !inv.fully_returned) : [{ name: invoiceName }]
		const loaded = []
		for (const inv of open) {
			const doc = await call("ecs_posnext.api.invoices.prepare_return_invoice", {
				invoice_name: inv.name,
				pos_opening_shift: props.posOpeningShift,
			})
			loaded.push(buildGroup(inv, doc))
		}
		if (request !== loadRequest) return
		groups.value = loaded.filter((g) => g.items.length)
		if (!groups.value.length) {
			showWarning(__("All items from this invoice have already been returned"))
			closeReturnModal()
			return
		}
		if (["stock", "wastage"].includes(props.defaultHandling)) handling.value = props.defaultHandling
		if (props.defaultReasonType) {
			returnReasonType.value = props.defaultReasonType
			returnReasonDetails.value = props.defaultReasonDetails || ""
		}
		if (!paymentMethods.value.length && props.posProfile) loadPaymentMethodsResource.reload()
	} catch (error) {
		if (request !== loadRequest) return
		console.error("Error loading the order to return:", error)
		returnModal.visible = false
		showError(extractErrorMessage(error, __("Failed to load invoice details")))
	} finally {
		if (request === loadRequest) loadingOrder.value = false
	}
}

function buildGroup(inv, doc) {
	const original = doc._original_invoice || {}
	// Real inflow per mode: invoice rows plus COD / Call Center Payment Entries
	const collection = doc._original_collection || { total_collected: 0, payments: [] }
	return {
		name: doc.return_against || inv.name,
		number: inv.custom_number_order || inv.name,
		is_addition: !!inv.is_addition,
		doc,
		customer_name: original.customer_name || doc.customer_name,
		grand_total: Math.abs(Number(original.grand_total) || 0),
		outstanding: Number(original.outstanding_amount) || 0,
		collected: Number(collection.total_collected) || 0,
		collection: collection.payments || [],
		// Tax row, not an item: refunded only when the user chooses to
		fee: doc._delivery_fee || null,
		refund_fee: false,
		items: (doc.items || [])
			.filter((item) => item.remaining_qty > 0)
			.map((item) => ({
				...item,
				name: item.sales_invoice_item,
				quantity: item.remaining_qty,
				return_qty: item.remaining_qty,
				selected: false,
				destination: null,
				to_stock: (doc._back_to_stock || []).includes(item.item_code),
				contents: contentsOf(item, doc._back_to_stock || []),
				open: null,
			})),
	}
}

// What the customer got inside a meal or an offer. A single choice (the size of a sandwich)
// is the item itself, so there is nothing to split. `index` is its place in the saved
// selection: the server reads the quantities from there.
function contentsOf(item, backToStock) {
	let picks = []
	try {
		const raw = item.custom_selected_components
		picks = typeof raw === "string" ? JSON.parse(raw || "[]") : raw || []
	} catch {
		picks = []
	}
	const contents = (Array.isArray(picks) ? picks : [])
		.map((pick, index) => ({ pick, index }))
		.filter(({ pick }) => pick?.item_code && !Number(pick.removed))
		.map(({ pick, index }) => ({
			index,
			item_name: pick.item_name || pick.item_code,
			// A recipe weight (350 g of fries) is one portion, not a count
			quantity: Number(pick.quantity || pick.qty || 1) > 20 ? 1 : Number(pick.quantity || pick.qty || 1),
			to_stock: backToStock.includes(pick.item_code),
			destination: null,
		}))
	return contents.length > 1 ? contents : []
}

// The return of one invoice, with the items picked from it
function invoicePayload(group) {
	const doc = group.doc
	const refundFee = canRefundFee(group) && group.refund_fee
	return {
		doctype: "Sales Invoice",
		pos_profile: props.posProfile,
		posa_pos_opening_shift: props.posOpeningShift,
		customer: doc.customer,
		company: doc.company,
		is_return: 1,
		return_against: group.name,
		// 0: the return settles on the original invoice, not on itself
		update_outstanding_for_self: 0,
		is_pos: 1,
		update_stock: 1,
		sales_team: (doc.sales_team || []).map((member) => ({
			sales_person: member.sales_person,
			allocated_percentage: member.allocated_percentage || 0,
		})),
		items: selectedOf(group).map((item) => ({
			item_code: item.item_code,
			item_name: item.item_name,
			qty: -Math.abs(item.return_qty),
			rate: item.rate,
			warehouse: item.warehouse,
			uom: item.uom,
			conversion_factor: item.conversion_factor || 1,
			// The original row, so ERPNext tracks what is left to return
			sales_invoice_item: item.name,
		})),
		refund_delivery_fee: refundFee ? 1 : 0,
		// The original's taxes (negated by make_sales_return); the server recomputes the
		// percentage ones on the items actually returned. The fee row goes only if refunded.
		taxes: (doc.taxes || [])
			.filter((t) => refundFee || !group.fee || t.description !== group.fee.description)
			.map((t) => ({
				charge_type: t.charge_type,
				account_head: t.account_head,
				description: t.description,
				rate: t.rate,
				cost_center: t.cost_center,
				included_in_print_rate: t.included_in_print_rate,
				row_id: t.row_id,
				tax_amount: t.tax_amount,
			})),
		payments: groupPayments(group).map((p) => ({
			mode_of_payment: p.mode_of_payment,
			amount: -Math.abs(p.amount),
		})),
		remarks: returnReason.value,
	}
}

function handlingPayload(group) {
	const items = selectedOf(group)
	if (handling.value === "loaded") {
		return { method: "loaded", employee: handlingEmployee.value, reason: returnReason.value, item_methods: null }
	}
	const goesTo = (item, where) =>
		destinationOf(item) === where || item.contents.some((c) => contentDestination(item, c) === where)
	const wasted = items.some((item) => goesTo(item, "wastage"))
	return {
		method: wasted ? "wastage" : "stock",
		employee: null,
		reason: returnReason.value,
		item_methods: wasted
			? Object.fromEntries(items.map((item) => [item.name, destinationOf(item)]))
			: null,
		// Only the contents that go another way than their item: { row: { index: where } }
		content_methods: wasted
			? Object.fromEntries(items.filter(isMixed).map((item) => [
				item.name,
				Object.fromEntries(item.contents
					.filter((c) => contentDestination(item, c) !== destinationOf(item))
					.map((c) => [c.index, contentDestination(item, c)])),
			]))
			: null,
	}
}

// Resource for submitting the return to the server. The first invoice is the return itself;
// the others travel with it and are submitted in the same request: all of them, or none.
const createReturnResource = createResource({
	url: "ecs_posnext.api.invoices.submit_invoice",
	makeParams: returnParams,
	auto: false,
	transform(data) {
		// Check if the response contains an error even on "success"
		if (data && data.exc) {
			throw data
		}
		return data
	},
	onSuccess(data) {
		submitError.value = ""
		isSubmitting.value = false
		emit("return-created", data)

		// Reload the invoice list to remove fully returned invoices
		loadInvoicesResource.reload()

		// Close return modal and go back to invoice list
		closeReturnModal()
		showSuccess(__("Return invoice {0} created successfully", [data.name]))
	},
	onError(error) {
		isSubmitting.value = false
		const errorMsg = extractErrorMessage(error)
		// Grace window expired → the order is already in the kitchen. Do NOT create the
		// return now; send it to the BRANCH MANAGER for approval on Need My Action.
		if (String(errorMsg).includes("RETURN_NEEDS_CALL_CENTER_APPROVAL")) {
			sendCallCenterReturnRequest()
			return
		}
		if (String(errorMsg).includes("RETURN_NEEDS_BRANCH_APPROVAL")) {
			sendBranchApprovalRequest()
			return
		}
		submitError.value = errorMsg
		console.error("Error creating return - full error object:", error)
		openErrorDialog(errorMsg)
	},
})

function returnParams() {
	const [main, ...others] = groups.value.filter((g) => selectedOf(g).length)
	const params = {
		invoice: JSON.stringify(invoicePayload(main)),
		data: JSON.stringify({
			return_handling: handlingPayload(main),
			addition_returns: others.map((g) => ({
				invoice: invoicePayload(g),
				return_handling: handlingPayload(g),
			})),
			// Additions the customer keeps, in whole or in part: the kitchen goes on with them
			keep_additions: groups.value
				.filter((g) => g.is_addition && !isWhole(g))
				.map((g) => g.name),
			return_source: props.returnSource || "User",
			branch_approved: 0, // the real sign-off happens server-side on approval
			cancelled_by_manager: props.approvedManager || null,
		}),
	}
	lastReturnParams = { ...params, sales_invoice: main.name }
	return params
}

const requestBranchApprovalResource = createResource({
	url: "ecs_posnext.api.branch_return_approval.request_branch_return_approval",
	auto: false,
})

// A Call Center order returned by a branch: the prepared return (items, refund, Wastage /
// Back to Stock) goes to the Call Center as a request; it is created when they approve it.
async function sendCallCenterReturnRequest() {
	if (!lastReturnParams) {
		openErrorDialog(__("Could not prepare the return request. Please retry."))
		return
	}
	try {
		await call("ecs_posnext.api.return_request.request_delivery_return", {
			sales_invoice: lastReturnParams.sales_invoice,
			reason_type: returnReasonType.value,
			reason_details: returnReasonDetails.value.trim(),
			return_handling: handling.value,
			invoice_payload: lastReturnParams.invoice,
			data_payload: lastReturnParams.data,
		})
		closeReturnModal()
		emit("request-sent")
		if (!props.requestOnly) window.frappe?.msgprint?.({
			title: __("Sent to the Call Center"),
			indicator: "orange",
			message: __(
				"This order was placed by the Call Center, so the return was sent to the Call Center for approval (Need My Action). It is created when they approve it."
			),
		})
		showSuccess(__("Return request sent to the Call Center."))
	} catch (e) {
		openErrorDialog(extractErrorMessage(e))
	}
}

// The Call Center chose the items of a request that came without them: the server makes the
// return and closes the request together, so one never stands without the other.
async function approveReturnRequest() {
	const params = returnParams()
	const result = await call("ecs_posnext.api.return_request.approve_delivery_return_request", {
		name: props.returnRequest,
		approved_manager: props.approvedManager,
		invoice_payload: params.invoice,
		data_payload: params.data,
	})
	emit("return-created", { name: result.return_invoice, request_approved: true })
	closeReturnModal()
}

async function sendBranchApprovalRequest() {
	if (!lastReturnParams) {
		openErrorDialog(__("Could not prepare the return for branch approval. Please retry."))
		return
	}
	try {
		await requestBranchApprovalResource.submit({
			sales_invoice: lastReturnParams.sales_invoice,
			invoice_payload: lastReturnParams.invoice,
			data_payload: lastReturnParams.data,
			reason: returnReason.value || "",
			return_source: props.returnSource || "User",
		})
		closeReturnModal()
		// A clear modal (not just a toast) so it's obvious the return didn't fail — it was
		// routed to the Branch Manager because the order is already in the kitchen.
		window.frappe?.msgprint?.({
			title: __("Sent for Branch Approval"),
			indicator: "orange",
			message: __(
				"This order has been in the kitchen longer than the return grace window, so the return needs Branch Manager approval. It has been sent to Need My Action → Branch Return Approvals."
			),
		})
		showSuccess(__("Sent to the Branch Manager for approval."))
	} catch (e) {
		openErrorDialog(extractErrorMessage(e))
	}
}

// Lifecycle hooks
onMounted(() => {
	if (props.posProfile) {
		loadPaymentMethodsResource.reload()
	}
	fetchReturnReasons().then((rows) => {
		returnReasons.value = rows
	})
	document.addEventListener("keydown", handleKeyboardShortcuts)
})

onUnmounted(() => {
	document.removeEventListener("keydown", handleKeyboardShortcuts)
	// Clean up any pending debounced search
	if (serverSearchTimeout) {
		clearTimeout(serverSearchTimeout)
		serverSearchTimeout = null
	}
})

// Watchers
watch(
	() => props.modelValue,
	(val) => {
		if (val) {
			// If a preselected invoice is provided, skip showing the invoice list dialog
			// and go directly to the Process Return modal
			if (props.preselectedInvoice?.name) {
				// Don't show the main dialog with invoice list - go directly to return modal
				showDialog.value = false
				checkValidityAndOpenModal(props.preselectedInvoice.name, true)
			} else {
				// Normal flow - show the invoice selection dialog
				loadInvoicesResource.reload()
			}
		} else {
			resetForm()
		}
	},
)

// Watch for preselectedInvoice changes to handle subsequent return requests
// This handles the case when the dialog is opened again with a different invoice
watch(
	() => props.preselectedInvoice,
	(newInvoice, oldInvoice) => {
		// Only trigger if modelValue is true and we have a new invoice
		if (
			props.modelValue &&
			newInvoice?.name &&
			newInvoice.name !== oldInvoice?.name
		) {
			showDialog.value = false
			checkValidityAndOpenModal(newInvoice.name, true)
		}
	},
)

// Clear search input when expired dialog closes
watch(
	() => returnExpiredDialog.visible,
	(val) => {
		if (!val) {
			invoiceListFilter.value = ""
		}
	},
)

// What is picked, per invoice
function selectedOf(group) {
	return group.items.filter((item) => item.selected && item.return_qty > 0)
}
function isWhole(group) {
	return group.items.every((item) => item.selected && item.return_qty >= item.quantity)
}
const hasSelection = computed(() => groups.value.some((g) => selectedOf(g).length))
const allSelected = computed(() => groups.value.length > 0 && groups.value.every(isWhole))
const orderTitle = computed(() =>
	groups.value.length ? __("Return order {0}", [groups.value[0].number]) : __("Process Return"),
)

// Delivery fee
function canRefundFee(group) {
	return !!group.fee && !group.fee.already_refunded && group.fee.collected !== false
}
function feeCancelled(group) {
	return (
		!!group.fee && !group.fee.already_refunded && group.fee.collected === false && isWhole(group)
	)
}

// Money: worked out per invoice. rate_with_tax includes the tax.
function lineTotal(item) {
	return roundCurrency(item.return_qty * (item.rate_with_tax || item.rate))
}
function groupTotal(group) {
	const items = selectedOf(group)
	if (!items.length) return 0
	const fee = canRefundFee(group) && group.refund_fee ? Number(group.fee.amount) || 0 : 0
	return roundCurrency(items.reduce((sum, item) => sum + lineTotal(item), 0) + fee)
}
// Never more than was collected. An invoice paid in part is refunded in proportion.
function groupRefundable(group) {
	const total = groupTotal(group)
	if (group.collected < 0.01) return 0
	if (group.outstanding > 0) {
		return roundCurrency(Math.min(total, group.collected * (total / (group.grand_total || 1))))
	}
	return roundCurrency(Math.min(total, group.collected))
}
// The refund rows of one invoice, spread over the modes it was paid with, in order
function groupPayments(group) {
	let remaining = groupRefundable(group)
	if (remaining <= 0 || refundMethod.value === "credit") return []
	const paid = group.collection.filter((p) => Math.abs(Number(p.amount) || 0) > 0)
	if (refundMethod.value !== "same" || !paid.length) {
		const mode = refundMethod.value !== "same" ? refundMethod.value : paymentMethods.value[0]?.mode_of_payment
		return [{ mode_of_payment: mode || "", amount: remaining }]
	}
	const rows = []
	paid.forEach((p, index) => {
		const isLast = index === paid.length - 1
		const amount = roundCurrency(isLast ? remaining : Math.min(remaining, Math.abs(Number(p.amount))))
		remaining = roundCurrency(remaining - amount)
		if (amount > 0) rows.push({ mode_of_payment: p.mode_of_payment, amount })
	})
	return rows
}
const returnTotal = computed(() =>
	roundCurrency(groups.value.reduce((sum, g) => sum + groupTotal(g), 0)),
)
const refundableTotal = computed(() =>
	roundCurrency(groups.value.reduce((sum, g) => sum + groupRefundable(g), 0)),
)
const refundSummary = computed(() => {
	if (refundMethod.value === "credit") {
		return `${__("Customer credit")} ${formatCurrency(refundableTotal.value)}`
	}
	const byMode = {}
	groups.value.flatMap(groupPayments).forEach((p) => {
		byMode[p.mode_of_payment] = (byMode[p.mode_of_payment] || 0) + p.amount
	})
	return Object.entries(byMode)
		.map(([mode, amount]) => `${mode} ${formatCurrency(amount)}`)
		.join(" + ")
})
const submitLabel = computed(() => {
	if (props.requestOnly) return __("Send the return request")
	if (!hasSelection.value) return __("Return")
	return refundableTotal.value > 0
		? __("Return {0}", [formatCurrency(refundableTotal.value)])
		: __("Return without a refund")
})

const hasOpenShift = computed(() => Boolean(props.posOpeningShift))

// Cache RTL direction check (only needs to run once per session)
const isRTL = document.documentElement.dir === "rtl"
const paymentSelectStyle = {
	backgroundPosition: isRTL ? "left 12px center" : "right 12px center",
}

// The first thing missing, said next to the button
function missingStep() {
	if (!hasSelection.value) return __("Choose at least one item.")
	if (handling.value === "loaded" && !handlingEmployee.value) {
		return __("Please select the employee the returned items are charged to.")
	}
	if (!returnReasonType.value) return __("Choose the return reason")
	if (!returnReasonDetails.value.trim()) return __("The explanation is required.")
	if (groups.value.flatMap(groupPayments).some((p) => !p.mode_of_payment)) {
		return __("Choose how to refund the customer.")
	}
	if (!hasOpenShift.value) return __("Open a shift before creating a return invoice.")
	return ""
}
watch([groups, handling, handlingEmployee, returnReasonType, returnReasonDetails, refundMethod], () => {
	submitError.value = ""
}, { deep: true })

// Shared filter function to avoid duplicate code
const filterInvoicesByTerm = (invoices, searchTerm) => {
	if (!searchTerm) return invoices
	const term = searchTerm.toLowerCase()
	return invoices.filter(
		(invoice) =>
			invoice.name.toLowerCase().includes(term) ||
			invoice.customer_name?.toLowerCase().includes(term) ||
			invoice.contact_mobile?.toLowerCase().includes(term),
	)
}

// Memoized search term to avoid recalculating in multiple computeds
const normalizedSearchTerm = computed(
	() => invoiceListFilter.value?.trim() || "",
)

const filteredInvoiceList = computed(() => {
	return filterInvoicesByTerm(invoiceList.value, normalizedSearchTerm.value)
})

// Autocomplete suggestions - reuses filtered list, just limits results
const searchSuggestions = computed(() => {
	if (normalizedSearchTerm.value.length < MIN_SEARCH_LENGTH) return []
	return filteredInvoiceList.value.slice(0, MAX_SUGGESTIONS)
})

// Debounce timer for server search (will be cleaned up on unmount)
let serverSearchTimeout = null

// Helper to check if search term looks like an invoice number
const looksLikeInvoiceNumber = (term) =>
	INVOICE_PATTERN.test(term) ||
	INVOICE_FORMAT_PATTERN.test(term) ||
	term.includes("-")

// Watch for search input changes and auto-search server when no local matches
watch(normalizedSearchTerm, (searchTerm) => {
	// Clear any pending search
	if (serverSearchTimeout) {
		clearTimeout(serverSearchTimeout)
		serverSearchTimeout = null
	}

	// Early exit conditions
	if (!searchTerm || searchTerm.length < MIN_SERVER_SEARCH_LENGTH) return
	if (!looksLikeInvoiceNumber(searchTerm)) return

	// Check if we already have this in local results (reuse filtered list)
	if (filteredInvoiceList.value.length > 0) return

	// Debounce server search
	serverSearchTimeout = setTimeout(() => {
		searchInvoiceByNumberResource.submit({
			search_term: searchTerm,
			pos_profile: props.posProfile,
		})
	}, SEARCH_DEBOUNCE_MS)
})

// Methods
function extractErrorMessage(
	error,
	fallbackMessage = __("Failed to create return invoice"),
) {
	if (!error) return fallbackMessage
	const serverMessage = pickServerMessage(error)
	if (serverMessage) return serverMessage.message
	if (error.messages?.length) return error.messages.join(", ")

	if (error._server_messages) {
		try {
			const serverMessages = JSON.parse(error._server_messages)
			const firstMessage = serverMessages[0] && JSON.parse(serverMessages[0])
			if (firstMessage?.message) return firstMessage.message
		} catch (parseError) {
			// Ignore JSON parse errors, continue to other extraction methods
		}
	}

	if (typeof error.exc === "string") {
		const validationMatch = error.exc.match(/ValidationError: (.+?)\\n/)
		if (validationMatch) return validationMatch[1]
	}

	if (error.httpStatusText && error.httpStatusText !== "Expectation Failed")
		return error.httpStatusText
	if (error.message && error.message !== "ValidationError") return error.message
	return fallbackMessage
}

function openErrorDialog(message, title = __("Validation Error")) {
	Object.assign(errorDialog, { visible: true, title, message })
}

function closeErrorDialog() {
	errorDialog.visible = false
}

// Resource for checking invoice return validity (defined early for use in helpers)
const checkInvoiceValidityResource = createResource({
	url: "ecs_posnext.api.invoices.check_invoice_return_validity",
	auto: false,
})

/**
 * Shared validity handler - processes validity response and shows appropriate UI
 * Returns true if invoice is valid, false otherwise
 */
function handleValidityResponse(validity) {
	if (validity.valid) return true

	if (validity.error_type === "return_period_expired") {
		Object.assign(returnExpiredDialog, {
			invoiceName: validity.invoice_name,
			invoiceDate: validity.invoice_date,
			daysSince: validity.days_since,
			allowedDays: validity.allowed_days,
			visible: true,
		})
	} else if (validity.error_type === "not_found") {
		showError(validity.message || __("Invoice not found"))
	} else {
		showError(validity.message || __("Cannot process return for this invoice"))
	}
	return false
}

/**
 * Opens the return screen on an order
 */
function openReturnModal(invoice) {
	loadOrder(invoice.name)
}

/**
 * Check validity and open return modal if valid
 * @param {string} invoiceName - Invoice name to check
 * @param {boolean} fallbackOnError - If true, opens modal directly on validity check error
 */
async function checkValidityAndOpenModal(invoiceName, fallbackOnError = false) {
	try {
		const validity = await checkInvoiceValidityResource.fetch({
			invoice_name: invoiceName,
		})
		if (handleValidityResponse(validity)) loadOrder(invoiceName)
	} catch (error) {
		console.error("Error checking invoice validity:", error)
		if (fallbackOnError) {
			// Fallback to direct open if validity check fails
			openReturnModal({ name: invoiceName })
		} else {
			showError(__("Failed to check invoice"))
		}
	}
}

/**
 * Search for an invoice directly by invoice number.
 */
async function searchInvoiceDirectly() {
	const searchTerm = normalizedSearchTerm.value
	if (!searchTerm || !looksLikeInvoiceNumber(searchTerm)) return
	await checkValidityAndOpenModal(searchTerm, false)
}

function closeReturnModal() {
	returnModal.visible = false
	resetForm()
	// Notify parent that the return dialog is closed
	emit("update:modelValue", false)
}

function toggleSelectAll() {
	const select = !allSelected.value
	groups.value.forEach((group) =>
		group.items.forEach((item) => {
			item.selected = select
			if (select) item.return_qty = item.quantity
		}),
	)
}

function changeQuantity(item, step) {
	item.return_qty = Math.min(item.quantity, Math.max(1, item.return_qty + step))
}

function destinationOf(item) {
	return item.destination || (handling.value === "stock" || item.to_stock ? "stock" : "wastage")
}
function contentDestination(item, content) {
	// Until someone chooses, a content follows its item, unless its own Item says it goes back
	return content.destination || item.destination || (content.to_stock ? "stock" : destinationOf(item))
}
function isMixed(item) {
	return item.contents.some((content) => contentDestination(item, content) !== destinationOf(item))
}
function showsContents(item) {
	return item.open ?? isMixed(item)
}
const destinationLabel = (where) => (where === "stock" ? __("Stock") : __("Wastage"))
const destinationClass = (where) =>
	where === "stock" ? "border-blue-500 bg-blue-50 text-blue-800" : "border-amber-500 bg-amber-50 text-amber-800"

// The item's own button moves the whole item, with everything inside it
function toggleDestination(group, item) {
	item.destination = !isMixed(item) && destinationOf(item) === "wastage" ? "stock" : "wastage"
	item.contents.forEach((content) => { content.destination = null })
}

function setHandling(value) {
	handling.value = value
	groups.value.forEach((group) => group.items.forEach((item) => {
		item.destination = null
		item.contents.forEach((content) => { content.destination = null })
	}))
}

function handleKeyboardShortcuts(event) {
	if (!returnModal.visible) return
	const isModifierPressed = event.ctrlKey || event.metaKey
	if (isModifierPressed && event.key === "Enter") {
		event.preventDefault()
		handleCreateReturn()
	}
	if (event.key === "Escape") closeReturnModal()
}

async function handleCreateReturn() {
	if (isSubmitting.value || loadingOrder.value) return
	const missing = missingStep()
	if (missing) {
		submitError.value = missing
		return
	}
	submitError.value = ""
	isSubmitting.value = true
	try {
		if (props.requestOnly) {
			returnParams()
			await sendCallCenterReturnRequest()
			return
		}
		if (props.returnRequest) {
			await approveReturnRequest()
			return
		}
		const result = await createReturnResource.submit()
		// Check if result contains an error (HTTP 417 might return error in response body)
		if (result && result.exc) {
			throw result
		}
	} catch (error) {
		console.error("Caught error in handleCreateReturn:", error)
		const errorMsg = String(extractErrorMessage(error))
		// Sent for approval instead (createReturnResource.onError)
		if (errorMsg.includes("RETURN_NEEDS_")) return
		if (!submitError.value) {
			submitError.value = errorMsg
			openErrorDialog(errorMsg)
		}
	} finally {
		isSubmitting.value = false
	}
}

function resetForm() {
	loadRequest++
	loadingOrder.value = false
	groups.value = []
	returnReasonType.value = ""
	returnReasonDetails.value = ""
	handling.value = "wastage"
	handlingEmployee.value = null
	handlingEmployeeSearch.value = ""
	handlingEmployees.value = []
	refundMethod.value = "same"
	showRefundOptions.value = false

	// Reset list and search state
	invoiceList.value = []
	invoiceListFilter.value = ""

	// Reset submission state
	submitError.value = ""
	isSubmitting.value = false

	// Reset modal/dialog state
	returnModal.visible = false
	errorDialog.visible = false
	errorDialog.message = ""
}

// Date formatter instance (reused for performance)
const dateFormatter = new Intl.DateTimeFormat(DEFAULT_LOCALE, DATE_FORMAT_OPTIONS)

function formatDate(dateStr) {
	if (!dateStr) return ""
	return dateFormatter.format(new Date(dateStr))
}

function formatCurrency(amount) {
	return formatCurrencyUtil(Number.parseFloat(amount || 0), props.currency)
}

// Autocomplete handler functions
function onSearchInput() {
	showSuggestions.value = true
	selectedSuggestionIndex.value = -1
}

function showSuggestionsOnFocus() {
	if (normalizedSearchTerm.value.length >= MIN_SEARCH_LENGTH) {
		showSuggestions.value = true
	}
}

function onSearchBlur() {
	// Delay to allow click on suggestion to register
	setTimeout(() => {
		showSuggestions.value = false
		selectedSuggestionIndex.value = -1
	}, 200)
}

function navigateSuggestion(direction) {
	if (!showSuggestions.value || searchSuggestions.value.length === 0) return

	const maxIndex = searchSuggestions.value.length - 1
	let newIndex = selectedSuggestionIndex.value + direction

	if (newIndex < -1) newIndex = maxIndex
	if (newIndex > maxIndex) newIndex = -1

	selectedSuggestionIndex.value = newIndex
}

function selectSuggestionOrSearch() {
	if (
		selectedSuggestionIndex.value >= 0 &&
		selectedSuggestionIndex.value < searchSuggestions.value.length
	) {
		// Select the highlighted suggestion
		selectSuggestion(searchSuggestions.value[selectedSuggestionIndex.value])
	} else if (invoiceListFilter.value?.trim()) {
		// No suggestion selected, try direct search
		closeSuggestions()
		searchInvoiceDirectly()
	}
}

async function selectSuggestion(invoice) {
	closeSuggestions()
	invoiceListFilter.value = invoice.name
	// Check validity first, with fallback to direct open on error
	await checkValidityAndOpenModal(invoice.name, true)
}

function closeSuggestions() {
	showSuggestions.value = false
	selectedSuggestionIndex.value = -1
}

function clearSearch() {
	invoiceListFilter.value = ""
	closeSuggestions()
	invoiceSearchInput.value?.focus()
}

// ============================================
// UX Enhancement Helper Functions
// ============================================

/**
 * Escape special regex characters in a string
 */
function escapeRegex(str) {
	return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")
}

/**
 * Highlight search matches in text with yellow background
 */
function highlightSearchMatch(text, searchTerm) {
	if (!text || !searchTerm) return text
	const escaped = escapeRegex(searchTerm.trim())
	if (!escaped) return text
	const regex = new RegExp(`(${escaped})`, "gi")
	return text.replace(regex, '<mark class="search-highlight">$1</mark>')
}
</script>

<style scoped>
/* Custom scrollbar for items list */
.overflow-y-auto::-webkit-scrollbar {
	width: 8px;
}

.overflow-y-auto::-webkit-scrollbar-track {
	background: #f1f1f1;
	border-radius: 4px;
}

.overflow-y-auto::-webkit-scrollbar-thumb {
	background: #cbd5e1;
	border-radius: 4px;
}

.overflow-y-auto::-webkit-scrollbar-thumb:hover {
	background: #94a3b8;
}

/* Smooth transitions */
input[type="number"]::-webkit-inner-spin-button,
input[type="number"]::-webkit-outer-spin-button {
	opacity: 1;
}

/* Payment select dropdown - arrow icon via background-image, position handled by inline style */
.payment-select {
	background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%236B7280'%3E%3Cpath stroke-linecap='round' stroke-linejoin='round' stroke-width='2' d='M19 9l-7 7-7-7'/%3E%3C/svg%3E");
	background-repeat: no-repeat;
	background-size: 20px;
}

/* Skeleton loading animation */
.skeleton-pulse {
	animation: skeleton-pulse 1.5s ease-in-out infinite;
}

@keyframes skeleton-pulse {
	0%, 100% {
		opacity: 1;
	}
	50% {
		opacity: 0.4;
	}
}

.skeleton-card {
	animation: skeleton-fade-in 0.3s ease-out;
}

@keyframes skeleton-fade-in {
	from {
		opacity: 0;
		transform: translateY(4px);
	}
	to {
		opacity: 1;
		transform: translateY(0);
	}
}

/* Search highlight styling */
:deep(.search-highlight) {
	background-color: #fef08a;
	padding: 0 2px;
	border-radius: 2px;
	font-weight: 600;
}

</style>
