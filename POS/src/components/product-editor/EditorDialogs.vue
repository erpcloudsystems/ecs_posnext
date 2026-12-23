<template>
	<!-- Choosing items -->
	<div v-if="picker.show" class="fixed inset-0 z-[80] flex items-start sm:items-center justify-center bg-black/50 p-3 sm:p-6" @mousedown.self="finishPicker([])" @keydown.esc="finishPicker([])">
		<div role="dialog" aria-modal="true" class="w-full max-w-2xl h-[85vh] max-h-[720px] bg-white rounded-2xl shadow-2xl flex flex-col overflow-hidden">
			<div class="px-5 pt-4 pb-3 border-b border-gray-200">
				<div class="flex items-start justify-between gap-3">
					<div>
						<h3 class="text-lg font-bold text-gray-900">{{ picker.title }}</h3>
						<p v-if="picker.hint" class="text-sm text-gray-600 mt-0.5">{{ picker.hint }}</p>
					</div>
					<button @click="finishPicker([])" class="p-2 -m-1 rounded-lg text-gray-600 hover:bg-gray-100" :aria-label="__('Close')"><FeatherIcon name="x" class="w-5 h-5"/></button>
				</div>
				<input ref="searchBox" v-model="text" @input="searchSoon" type="search" :placeholder="__('Search by name or code')" class="mt-3 w-full h-11 px-4 rounded-lg border border-gray-300 text-base text-gray-900 focus:ring-2 focus:ring-blue-500 focus:border-blue-500"/>
				<div v-if="picker.kinds.length > 1" class="flex flex-wrap gap-2 mt-3">
					<button v-for="k in picker.kinds" :key="k" @click="picker.kind = k; search()" class="px-3 py-1.5 rounded-full border text-sm font-medium" :class="picker.kind === k ? 'bg-[#1a1a2e] border-[#1a1a2e] text-white' : 'bg-white border-gray-300 text-gray-800 hover:bg-gray-50'">{{ kindLabels[k] }}</button>
				</div>
			</div>

			<div class="flex-1 overflow-y-auto" ref="listBox">
				<div v-if="error" class="p-6 text-center text-red-700">{{ error }} <button @click="search()" class="underline font-semibold">{{ __("Try again") }}</button></div>
				<div v-else-if="!items.length" class="p-10 text-center text-gray-600">{{ loading ? __("Loading...") : __("No item matches the search.") }}</div>
				<button v-for="item in items" :key="item.item_code" @click="choose(item)" :disabled="isTaken(item)" class="w-full px-5 py-3 flex items-center gap-3 text-start border-b border-gray-100 disabled:opacity-50" :class="isChosen(item) ? 'bg-blue-50' : 'hover:bg-gray-50'">
					<span v-if="picker.multiple" class="w-5 h-5 rounded border flex items-center justify-center flex-shrink-0" :class="isChosen(item) || isTaken(item) ? 'bg-blue-600 border-blue-600 text-white' : 'border-gray-400'"><FeatherIcon v-if="isChosen(item) || isTaken(item)" name="check" class="w-4 h-4"/></span>
					<span class="flex-1 min-w-0"><ItemName :item="item"/></span>
					<span v-if="isTaken(item)" class="text-xs font-medium text-gray-700">{{ __("Already added") }}</span>
					<span v-else-if="!item.recipe" class="px-2 py-0.5 rounded bg-amber-100 text-amber-900 text-xs font-medium">{{ __("No recipe") }}</span>
					<span v-else-if="item.stock" class="text-xs text-gray-600">{{ item.uom }}</span>
				</button>
				<button v-if="items.length < total" @click="search(true)" :disabled="loading" class="w-full py-3 text-sm font-semibold text-blue-700 hover:bg-blue-50">{{ __("Show more ({0} left)", [total - items.length]) }}</button>
			</div>

			<div v-if="picker.multiple" class="px-5 py-3 border-t border-gray-200 flex items-center justify-between gap-3">
				<span class="text-sm text-gray-700">{{ __("{0} chosen", [chosen.length]) }}</span>
				<div class="flex gap-2">
					<button @click="finishPicker([])" class="px-4 py-2 rounded-lg border border-gray-300 text-sm font-medium text-gray-800 hover:bg-gray-50">{{ __("Cancel") }}</button>
					<button @click="finishPicker(chosen)" :disabled="!chosen.length" class="px-5 py-2 rounded-lg bg-blue-600 text-white text-sm font-bold hover:bg-blue-700 disabled:opacity-40">{{ __("Add") }}</button>
				</div>
			</div>
		</div>
	</div>

	<!-- A question -->
	<div v-if="question.show" class="fixed inset-0 z-[80] flex items-center justify-center bg-black/50 p-4" @mousedown.self="answer(null)">
		<div role="alertdialog" aria-modal="true" class="w-full max-w-md bg-white rounded-2xl shadow-2xl p-5">
			<h3 class="text-lg font-bold text-gray-900">{{ question.title }}</h3>
			<p v-if="question.text" class="mt-2 text-sm text-gray-700 leading-relaxed">{{ question.text }}</p>
			<div class="mt-5 flex flex-wrap justify-end gap-2">
				<button @click="answer(null)" class="px-4 py-2 rounded-lg border border-gray-300 text-sm font-medium text-gray-800 hover:bg-gray-50">{{ __("Cancel") }}</button>
				<button v-for="c in question.choices" :key="c.value" @click="answer(c.value)" class="px-4 py-2 rounded-lg text-sm font-bold text-white" :class="c.danger ? 'bg-red-600 hover:bg-red-700' : 'bg-blue-600 hover:bg-blue-700'">{{ c.label }}</button>
			</div>
		</div>
	</div>
</template>

<script setup>
import { call, FeatherIcon } from "frappe-ui"
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue"
import ItemName from "./ItemName.vue"
import { answer, closeAll, finishPicker, picker, question } from "./useEditorDialogs"

const text = ref("")
const items = ref([])
const total = ref(0)
const chosen = ref([])
const loading = ref(false)
const error = ref("")
const searchBox = ref(null)
const listBox = ref(null)
const kindLabels = computed(() => ({ all: __("All Items"), stock: __("Stock items"), sale: __("Items for sale"), combo: __("Combos") }))
let timer = null
let turn = 0 // an answer that arrives after a newer search is thrown away

watch(() => picker.show, (open) => {
	clearTimeout(timer)
	if (!open) { turn++; return }
	text.value = ""
	chosen.value = []
	items.value = []
	search()
	nextTick(() => searchBox.value?.focus())
})

function searchSoon() {
	clearTimeout(timer)
	timer = setTimeout(() => search(), 250)
}

async function search(more = false) {
	const mine = ++turn
	loading.value = true
	error.value = ""
	try {
		const res = await call("ecs_posnext.api.product_editor.search_items", { txt: text.value, kind: picker.kind, start: more ? items.value.length : 0 })
		if (mine !== turn) return
		items.value = more ? [...items.value, ...res.items] : res.items
		total.value = res.total
		if (!more) nextTick(() => listBox.value?.scrollTo?.(0, 0))
	} catch (e) {
		if (mine === turn) error.value = e.messages?.[0] || e.message || __("The items could not be loaded.")
	}
	if (mine === turn) loading.value = false
}

const isTaken = (item) => picker.taken.includes(item.item_code)
const isChosen = (item) => chosen.value.some((c) => c.item_code === item.item_code)

function choose(item) {
	if (!picker.multiple) return finishPicker([item])
	chosen.value = isChosen(item) ? chosen.value.filter((c) => c.item_code !== item.item_code) : [...chosen.value, item]
}

const onKey = (e) => { if (e.key === "Escape") closeAll() }
onMounted(() => document.addEventListener("keydown", onKey))
onBeforeUnmount(() => { document.removeEventListener("keydown", onKey); clearTimeout(timer); closeAll() })
</script>
