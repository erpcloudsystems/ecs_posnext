<template>
	<div class="fixed inset-0 z-[70] flex items-center justify-center bg-black/50 p-4" @mousedown.self="$emit('close')">
		<form role="dialog" aria-modal="true" class="w-full max-w-md max-h-[90vh] bg-white rounded-2xl shadow-2xl flex flex-col" @submit.prevent="save">
			<div class="px-5 py-4 border-b border-gray-200">
				<h3 class="text-lg font-bold text-gray-900">{{ __("Extra Price") }}</h3>
				<p class="text-sm text-gray-700 mt-1">{{ __("Added to the price of the combo when the cashier chooses: {0}", [option.item_name]) }}</p>
			</div>
			<div class="p-5 overflow-y-auto space-y-3">
				<label v-for="p in rows" :key="p.price_list" class="flex items-center justify-between gap-3 text-sm font-semibold text-gray-900">{{ p.price_list }}<input v-model="p.price" type="number" min="0" step="any" dir="ltr" :placeholder="String(other || 0)" class="price"/></label>
				<label class="flex items-center justify-between gap-3 pt-3 border-t border-gray-200 text-sm font-semibold text-gray-900">{{ __("Any other price list") }}<input v-model="other" type="number" min="0" step="any" dir="ltr" placeholder="0" class="price"/></label>
				<label class="flex items-center gap-2 pt-3 border-t border-gray-200 text-sm text-gray-800"><input v-model="all" type="checkbox" class="w-4 h-4 rounded border-gray-400"/>{{ __("Use the same extra price for the whole section") }}</label>
			</div>
			<div class="px-5 py-3 border-t border-gray-200 flex justify-end gap-2">
				<button type="button" @click="$emit('close')" class="px-4 py-2 rounded-lg border border-gray-300 text-sm font-medium text-gray-800 hover:bg-gray-50">{{ __("Cancel") }}</button>
				<button type="submit" class="px-5 py-2 rounded-lg bg-blue-600 text-white text-sm font-bold hover:bg-blue-700">{{ __("Done") }}</button>
			</div>
		</form>
	</div>
</template>

<script setup>
import { ref } from "vue"

const props = defineProps({ option: { type: Object, required: true }, priceLists: { type: Array, required: true } })
const emit = defineEmits(["close", "save"])

const now = Object.fromEntries((props.option.extra_prices || []).map((p) => [p.price_list, p.price]))
const names = [...new Set([...props.priceLists.map((p) => p.name), ...Object.keys(now)])].filter(Boolean)
const rows = ref(names.map((name) => ({ price_list: name, price: now[name] ?? "" })))
const other = ref(props.option.extra_price || "")
const all = ref(false)

function save() {
	emit("save", {
		extra_prices: rows.value.filter((p) => p.price !== "" && p.price !== null).map((p) => ({ price_list: p.price_list, price: Number(p.price) || 0 })),
		extra_price: Number(other.value) || 0,
	}, all.value)
}
</script>

<style scoped>
.price{@apply w-32 h-10 px-3 rounded-lg border border-gray-300 text-center text-sm font-semibold text-gray-900 focus:ring-2 focus:ring-blue-500}
</style>
