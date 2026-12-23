<template>
	<!-- A list of items with a quantity: the recipe, or one of the packaging lists -->
	<section class="rounded-xl border border-gray-200 bg-white">
		<header class="px-4 py-3 border-b border-gray-200">
			<h3 class="text-base font-bold text-gray-900">{{ title }} <span v-if="rows.length" class="text-sm font-semibold text-gray-600">({{ rows.length }})</span></h3>
			<p v-if="hint" class="text-sm text-gray-600 mt-0.5">{{ hint }}</p>
		</header>
		<div v-if="!rows.length" class="px-4 py-5 text-sm text-gray-600">{{ empty }}</div>
		<div v-for="(row, i) in rows" :key="row.item_code + i" class="px-4 py-3 border-b border-gray-100 flex flex-wrap items-center gap-x-4 gap-y-2">
			<div class="flex-1 min-w-[180px]">
				<ItemName :item="info(row)"/>
				<span v-if="problem(row)" class="inline-block mt-1 px-2 py-0.5 rounded bg-red-100 text-red-800 text-xs font-semibold">{{ problem(row) }}</span>
			</div>
			<label class="flex items-center gap-2 text-sm text-gray-800">
				<span>{{ __("Quantity") }}</span>
				<input v-model.number="row.qty" type="number" min="0" step="any" dir="ltr" class="w-24 h-9 px-2 rounded-lg border border-gray-300 text-center text-sm font-semibold text-gray-900 focus:ring-2 focus:ring-blue-500"/>
				<bdi class="min-w-[40px]">{{ row.uom || info(row).uom }}</bdi>
			</label>
			<slot name="row" :row="row"/>
			<div class="flex gap-2">
				<ToolButton icon="repeat" @click="$emit('replace', row)">{{ __("Replace") }}</ToolButton>
				<ToolButton icon="trash-2" danger :aria-label="__('Delete')" :title="__('Delete')" @click="rows.splice(i, 1)"/>
			</div>
		</div>
		<footer class="px-4 py-3 flex flex-wrap gap-2">
			<ToolButton icon="plus" primary @click="$emit('add')">{{ __("Add") }}</ToolButton>
			<ToolButton icon="copy" @click="$emit('copy')">{{ __("Copy from another item") }}</ToolButton>
			<slot name="tools"/>
		</footer>
	</section>
</template>

<script setup>
import ItemName from "./ItemName.vue"
import ToolButton from "./ToolButton.vue"

const props = defineProps({
	title: String,
	hint: String,
	empty: String,
	rows: { type: Array, required: true }, // changed in place, like the rest of the item
	items: { type: Object, required: true }, // {code: what the server knows about the item}
	materials: Boolean, // only stock items make sense here
})
defineEmits(["add", "copy", "replace"])

const info = (row) => props.items[row.item_code] || { item_code: row.item_code, item_name: row.item_name }

function problem(row) {
	const item = props.items[row.item_code]
	if (item === undefined) return ""
	if (item === null) return __("Item not found")
	if (item.disabled) return __("Disabled item")
	if (props.materials && !item.stock) return __("Not a stock item")
	if (props.materials && row.uom && item.uom && row.uom !== item.uom) return __("Written in {0}, but the stock is in {1}", [row.uom, item.uom])
	return ""
}
</script>
