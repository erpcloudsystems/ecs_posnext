<template>
	<teleport to="body">
		<div class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50" @click.self="$emit('close')">
			<div class="bg-white rounded-xl shadow-2xl w-full max-w-2xl max-h-[85vh] flex flex-col overflow-hidden">
				<div class="flex items-center justify-between px-6 py-4 border-b border-gray-200">
					<div class="flex items-center gap-3">
						<h3 class="text-xl font-bold text-gray-900">{{ order.custom_number_order || order.name }}</h3>
						<span :class="statusClass" class="px-2.5 py-0.5 rounded-full text-sm font-medium">{{ __(status) }}</span>
					</div>
					<button @click="$emit('close')" :aria-label="__('Close')" class="p-1 text-gray-600 hover:text-gray-900 rounded-lg hover:bg-gray-100">
						<svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
							<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
						</svg>
					</button>
				</div>
				<div class="p-6 overflow-auto text-base text-gray-900">
					<div class="font-semibold">{{ order.customer_name || order.customer }}</div>
					<div v-if="order.mobile_no || order.other_mobile_no" dir="ltr" class="text-start">{{ [order.mobile_no, order.other_mobile_no].filter(Boolean).join(" / ") }}</div>
					<div class="text-gray-700">
						{{ [__(order.custom_order_type || ""), order.branch, order.posting_date].filter(Boolean).join(" · ") }}
						<template v-if="driver"> · {{ driver }}</template>
					</div>
					<div v-for="inv in [order, ...(order.supplements || [])]" :key="inv.name" class="mt-4 pt-3 border-t border-gray-200">
						<div v-if="inv !== order" class="mb-1 font-semibold text-indigo-700">{{ __("Addition") }} {{ inv.custom_number_order }}</div>
						<div v-for="(item, idx) in inv.items" :key="idx" class="flex items-start justify-between gap-4 py-1.5">
							<div class="min-w-0">
								{{ item.item_name }} × {{ item.qty }}
								<span v-if="returnedQty(inv, idx)" class="ms-1 px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-sm font-semibold">{{ __("Returned") }}: {{ returnedQty(inv, idx) }}</span>
								<ComboComponentsTree :components="item.custom_selected_components" class="mt-0.5" />
							</div>
							<div class="font-medium">{{ formatNumber(item.amount) }}</div>
						</div>
					</div>
					<div class="mt-4 pt-3 border-t border-gray-200 space-y-1">
						<div v-if="returnedTotal(order) > 0" class="flex justify-between text-amber-800"><span>{{ __("Returned") }}</span><span>{{ formatNumber(returnedTotal(order)) }}</span></div>
						<div class="flex justify-between text-lg font-bold"><span>{{ __("Total") }}</span><span>{{ formatNumber(netTotal(order)) }}</span></div>
						<div v-if="amountDue(order) > 0" class="flex justify-between font-semibold text-red-600"><span>{{ __("Outstanding") }}</span><span>{{ formatNumber(amountDue(order)) }}</span></div>
					</div>
				</div>
			</div>
		</div>
	</teleport>
</template>

<script setup>
// One order at a glance, inside the POS: who, what, what came back, what is due.
import ComboComponentsTree from "@/components/common/ComboComponentsTree.vue"
import { amountDue, netTotal, returnedQty, returnedTotal } from "@/utils/orderSummary"
import { __ } from "@/utils/translation"

defineProps({
	order: { type: Object, required: true },
	status: { type: String, default: "" },
	statusClass: { type: String, default: "" },
	driver: { type: String, default: "" },
})
defineEmits(["close"])

const formatNumber = (value) =>
	new Intl.NumberFormat(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(value || 0)
</script>
