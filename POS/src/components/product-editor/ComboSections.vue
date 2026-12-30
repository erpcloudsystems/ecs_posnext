<template>
	<div class="space-y-4">
		<div class="flex flex-wrap items-end justify-between gap-3">
			<div>
				<h2 class="text-lg font-bold text-gray-900">{{ __("Combo Sections") }} <span class="text-sm font-semibold text-gray-600">({{ sections.length }})</span></h2>
				<p class="text-sm text-gray-700">{{ __("Each section is one question the cashier asks the customer.") }}</p>
			</div>
			<div class="flex flex-wrap gap-2">
				<ToolButton icon="copy" @click="copySections">{{ __("Copy sections from another combo") }}</ToolButton>
				<ToolButton v-if="sections.length > 1" :icon="allClosed ? 'maximize-2' : 'minimize-2'" @click="closeEvery(!allClosed)">{{ allClosed ? __("Open all") : __("Close all") }}</ToolButton>
			</div>
		</div>

		<section v-for="(sec, si) in sections" :key="keyOf(sec)" class="rounded-xl border bg-white" :class="sec.paused ? 'border-amber-400' : 'border-gray-300'">
			<header class="p-3 sm:p-4 flex flex-wrap items-center gap-2" :class="[sec.paused ? 'bg-amber-50' : 'bg-gray-50', closed.has(keyOf(sec)) ? 'rounded-xl' : 'rounded-t-xl border-b border-gray-200']">
				<button @click="toggle(sec)" class="w-9 h-9 rounded-lg bg-[#1a1a2e] text-white text-sm font-bold flex-shrink-0" :title="closed.has(keyOf(sec)) ? __('Open') : __('Close')" :aria-expanded="!closed.has(keyOf(sec))">{{ si + 1 }}</button>
				<input v-model="sec.name" :placeholder="__('Section name, for example: Choose the sauce')" class="flex-1 min-w-[180px] h-10 px-3 rounded-lg border border-gray-300 bg-white text-base font-semibold text-gray-900 focus:ring-2 focus:ring-blue-500"/>
				<div class="flex gap-1.5">
					<ToolButton icon="arrow-up" :disabled="!si" :title="__('Move up')" :aria-label="__('Move up')" @click="move(sections, si, -1)"/>
					<ToolButton icon="arrow-down" :disabled="si === sections.length - 1" :title="__('Move down')" :aria-label="__('Move down')" @click="move(sections, si, 1)"/>
					<ToolButton icon="copy" @click="duplicate(sec, si)">{{ __("Copy") }}</ToolButton>
					<ToolButton :icon="sec.paused ? 'play' : 'pause'" :active="sec.paused" @click="sec.paused = !sec.paused">{{ sec.paused ? __("Resume") : __("Pause") }}</ToolButton>
					<ToolButton icon="trash-2" danger :title="__('Delete')" :aria-label="__('Delete')" @click="removeSection(sec, si)"/>
				</div>
				<p class="w-full text-sm font-medium" :class="sec.paused ? 'text-amber-900' : 'text-blue-800'">{{ sectionMeaning(sec, __) }}</p>
			</header>

			<div v-if="!closed.has(keyOf(sec))" class="p-3 sm:p-4">
				<!-- How many the cashier picks. Nothing to ask when everything is added automatically -->
				<div v-if="sectionCounts(sec).choices || !sectionCounts(sec).fixed" class="flex flex-wrap items-center gap-x-5 gap-y-2 mb-3 text-sm text-gray-900">
					<div class="inline-flex rounded-lg border border-gray-300 overflow-hidden" role="group">
						<button @click="require(sec, true)" :aria-pressed="!!sec.is_required" class="px-3 h-9 font-semibold" :class="sec.is_required ? 'bg-[#1a1a2e] text-white' : 'bg-white hover:bg-gray-50'">{{ __("Must choose") }}</button>
						<button @click="require(sec, false)" :aria-pressed="!sec.is_required" class="px-3 h-9 font-semibold border-s border-gray-300" :class="!sec.is_required ? 'bg-[#1a1a2e] text-white' : 'bg-white hover:bg-gray-50'">{{ __("Optional") }}</button>
					</div>
					<label v-if="sec.is_required && sec.max_qty > 1" class="flex items-center gap-2">{{ __("At least") }}<input v-model.number="sec.min_qty" type="number" min="1" dir="ltr" class="num w-16"/></label>
					<label class="flex items-center gap-2">{{ __("At most") }}<input v-model.number="sec.max_qty" @change="keepOrder(sec)" type="number" min="1" dir="ltr" class="num w-16"/></label>
				</div>

				<div class="space-y-2">
					<div v-for="(opt, oi) in sec.options" :key="opt.item_code + oi" class="rounded-lg border p-3" :class="opt.paused ? 'bg-amber-50 border-amber-300' : 'bg-white border-gray-200'">
						<div class="flex flex-wrap items-center gap-x-3 gap-y-2">
							<div class="flex-1 min-w-[150px]">
								<ItemName :item="info(opt)"/>
								<span v-if="note(opt)" :class="note(opt).class" class="inline-block mt-1 px-2 py-0.5 rounded text-xs font-semibold">{{ note(opt).text }}</span>
							</div>
							<div v-if="!opt.has_variants" class="flex flex-wrap gap-2">
								<button @click="opt.is_fixed = !opt.is_fixed" :aria-pressed="!!opt.is_fixed" :title="__('Added to every order without asking, shown in the kitchen and taken out of stock.')" class="chip" :class="opt.is_fixed ? 'chip-on' : 'chip-off'">{{ __("Added automatically") }}</button>
								<button v-if="!opt.is_fixed" @click="opt.default_selected = !opt.default_selected" :aria-pressed="!!opt.default_selected" :title="__('Already chosen when the window opens. The cashier can change it.')" class="chip" :class="opt.default_selected ? 'chip-on' : 'chip-off'">{{ __("Chosen by default") }}</button>
								<button v-else @click="opt.allow_without = opt.allow_without === false" :aria-pressed="opt.allow_without !== false" :title="__('The customer can ask for the order without it, like lettuce. Switch it off for what the dish cannot be made without, like bread.')" class="chip" :class="opt.allow_without !== false ? 'chip-on' : 'chip-off'">{{ __("Can be removed") }}</button>
							</div>
							<ToolButton v-else :icon="opt.expanded ? 'chevron-up' : 'chevron-down'" @click="opt.expanded = !opt.expanded">{{ __("{0} variants", [(opt.variants || []).length]) }}</ToolButton>
							<label class="flex items-center gap-2 text-sm text-gray-800">{{ __("Quantity") }}<input v-model.number="opt.qty" type="number" min="0" step="any" dir="ltr" class="num w-16"/></label>
							<button v-if="!opt.has_variants && !opt.is_fixed || Number(opt.extra_price) || (opt.extra_prices || []).length" @click="pricing = { opt, sec }" class="h-9 px-3 rounded-lg border text-sm font-semibold" :class="extraPriceText(opt, __) ? 'border-green-600 text-green-800 bg-green-50 hover:bg-green-100' : 'border-gray-300 text-gray-700 bg-white hover:bg-gray-50'">
								<bdi>{{ extraPriceText(opt, __) || __("No extra price") }}</bdi>
							</button>
							<div class="flex flex-wrap gap-1.5 ms-auto">
								<ToolButton icon="arrow-up" :disabled="!oi" :title="__('Move up')" :aria-label="__('Move up')" @click="move(sec.options, oi, -1)"/>
								<ToolButton icon="arrow-down" :disabled="oi === sec.options.length - 1" :title="__('Move down')" :aria-label="__('Move down')" @click="move(sec.options, oi, 1)"/>
								<ToolButton icon="repeat" @click="replace(sec, opt)">{{ __("Replace") }}</ToolButton>
								<ToolButton :icon="opt.paused ? 'play' : 'pause'" :active="opt.paused" @click="opt.paused = !opt.paused">{{ opt.paused ? __("Resume") : __("Pause") }}</ToolButton>
								<ToolButton icon="trash-2" danger :title="__('Delete')" :aria-label="__('Delete')" @click="sec.options.splice(oi, 1)"/>
							</div>
						</div>
						<!-- The variants of a template used as one option -->
						<div v-if="opt.has_variants && opt.expanded" class="mt-3 rounded-lg border border-gray-200 divide-y divide-gray-100">
							<p class="px-3 py-2 text-xs text-gray-700">{{ __("Lock group: write the same word on the options that go together, for example Regular or Spicy.") }}</p>
							<div v-for="(vr, vi) in opt.variants" :key="vr.item_code" class="px-3 py-2 flex flex-wrap items-center gap-2">
								<div class="flex-1 min-w-[160px]"><ItemName :item="info(vr)"/></div>
								<button @click="vr.is_fixed = !vr.is_fixed" class="chip" :class="vr.is_fixed ? 'chip-on' : 'chip-off'">{{ __("Added automatically") }}</button>
								<button v-if="!vr.is_fixed" @click="vr.default_selected = !vr.default_selected" class="chip" :class="vr.default_selected ? 'chip-on' : 'chip-off'">{{ __("Chosen by default") }}</button>
								<button v-else @click="vr.allow_without = vr.allow_without === false" class="chip" :class="vr.allow_without !== false ? 'chip-on' : 'chip-off'">{{ __("Can be removed") }}</button>
								<input v-model="vr.lock_group" :placeholder="__('Lock group')" class="num w-28"/>
								<button @click="pricing = { opt: vr, sec }" class="h-9 px-3 rounded-lg border border-gray-300 text-sm font-semibold text-gray-800"><bdi>{{ extraPriceText(vr, __) || __("No extra price") }}</bdi></button>
								<ToolButton icon="trash-2" danger :aria-label="__('Delete')" @click="opt.variants.splice(vi, 1)"/>
							</div>
						</div>
					</div>
				</div>
				<div class="mt-3"><ToolButton icon="plus" primary @click="add(sec)">{{ __("Add items to this section") }}</ToolButton></div>
			</div>
		</section>

		<button @click="addSection" class="w-full h-12 rounded-xl border-2 border-dashed border-gray-400 text-sm font-bold text-gray-800 hover:border-blue-500 hover:text-blue-700">+ {{ __("Add a new section") }}</button>

		<ExtraPriceDialog v-if="pricing" :option="pricing.opt" :price-lists="priceLists" @close="pricing = null" @save="setExtra"/>

		<!-- Which sections to copy -->
		<div v-if="source" class="fixed inset-0 z-[70] flex items-center justify-center bg-black/50 p-4" @mousedown.self="source = null">
			<div role="dialog" aria-modal="true" class="w-full max-w-lg max-h-[85vh] bg-white rounded-2xl shadow-2xl flex flex-col">
				<h3 class="px-5 py-4 border-b border-gray-200 text-lg font-bold text-gray-900">{{ __("Sections of {0}", [source.name]) }}</h3>
				<div class="p-5 overflow-y-auto space-y-2">
					<label v-for="(s, i) in source.sections" :key="i" class="flex items-start gap-3 p-3 rounded-lg border border-gray-200 cursor-pointer hover:bg-gray-50">
						<input v-model="s.chosen" type="checkbox" class="mt-1 w-4 h-4 rounded border-gray-400"/>
						<span><span class="block text-sm font-bold text-gray-900">{{ s.name }}</span><span class="block text-sm text-gray-700">{{ s.options.map((o) => o.item_name).join("، ") }}</span></span>
					</label>
				</div>
				<div class="px-5 py-3 border-t border-gray-200 flex justify-end gap-2">
					<button @click="source = null" class="px-4 py-2 rounded-lg border border-gray-300 text-sm font-medium text-gray-800 hover:bg-gray-50">{{ __("Cancel") }}</button>
					<button @click="takeSections" :disabled="!source.sections.some((s) => s.chosen)" class="px-5 py-2 rounded-lg bg-blue-600 text-white text-sm font-bold hover:bg-blue-700 disabled:opacity-40">{{ __("Copy") }}</button>
				</div>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, ref } from "vue"
import { extraPriceText, freeName, newOption, sectionCounts, sectionMeaning } from "@/utils/comboSections"
import ExtraPriceDialog from "./ExtraPriceDialog.vue"
import ItemName from "./ItemName.vue"
import ToolButton from "./ToolButton.vue"
import { ask, keptQuantity, pickItems } from "./useEditorDialogs"

const props = defineProps({
	sections: { type: Array, required: true }, // changed in place, like the rest of the item
	items: { type: Object, required: true },
	priceLists: { type: Array, required: true },
	itemCode: String,
	readSections: { type: Function, required: true }, // (item code) => {name, sections}
	loadVariants: { type: Function, required: true },
})
const emit = defineEmits(["items"]) // items were added: the page learns about them

const pricing = ref(null)
const source = ref(null)
const closed = ref(new Set())
const keys = new WeakMap()
let lastKey = 0
function keyOf(section) {
	if (!keys.has(section)) keys.set(section, ++lastKey)
	return keys.get(section)
}
const allClosed = computed(() => props.sections.length > 0 && props.sections.every((s) => closed.value.has(keyOf(s))))
function toggle(section) {
	const next = new Set(closed.value)
	if (!next.delete(keyOf(section))) next.add(keyOf(section))
	closed.value = next
}
const closeEvery = (close) => { closed.value = new Set(close ? props.sections.map(keyOf) : []) }

const info = (opt) => props.items[opt.item_code] || { item_code: opt.item_code, item_name: opt.item_name }

function note(opt) {
	if (opt.paused) return { text: __("Paused"), class: "bg-amber-200 text-amber-900" }
	const item = props.items[opt.item_code]
	if (opt.has_variants || item === undefined) return null
	if (item === null) return { text: __("Item not found"), class: "bg-red-100 text-red-800" }
	if (item.disabled) return { text: __("Disabled item"), class: "bg-red-100 text-red-800" }
	if (!item.recipe) return { text: __("No recipe"), class: "bg-amber-100 text-amber-900" }
	return null
}

function move(list, index, step) {
	const [row] = list.splice(index, 1)
	list.splice(index + step, 0, row)
}

function require(section, on) {
	section.is_required = on
	if (on && !(section.min_qty > 0)) section.min_qty = 1
}

// "At least" is hidden when one is the most, so it must not stay higher than what is seen
function keepOrder(section) {
	section.max_qty = Math.max(Math.floor(Number(section.max_qty)) || 1, 1)
	if (section.min_qty > section.max_qty) section.min_qty = section.max_qty
}

const codesOf = (section) => section.options.map((o) => o.item_code)
// The combo cannot be an option of itself
const taken = (section) => [...codesOf(section), props.itemCode].filter(Boolean)

async function add(section) {
	const items = await pickItems({ title: __("Add items to: {0}", [section.name || __("New section")]), kinds: ["all", "sale", "stock"], multiple: true, taken: taken(section) })
	if (!items.length) return
	emit("items", items)
	for (const item of items) section.options.push(await asOption(item))
}

async function asOption(item) {
	const option = newOption(item)
	if (item.template) Object.assign(option, { has_variants: true, expanded: true, variants: (await props.loadVariants(item.item_code)).map(newOption) })
	return option
}

async function replace(section, option) {
	const [item] = await pickItems({
		title: __("Replace: {0}", [info(option).item_name]),
		hint: __("The extra price and the other choices stay as they are."),
		kinds: ["all", "sale", "stock"],
		taken: taken(section),
	})
	if (!item) return
	emit("items", [item])
	// 125 grams of potatoes must not become 125 bottles: a quantity above one is asked about
	const qty = await keptQuantity(option.qty, item.item_name)
	if (qty === null) return
	const { has_variants, variants, expanded, item_code, item_name } = await asOption(item)
	Object.assign(option, { has_variants, variants, expanded, item_code, item_name, qty })
}

function setExtra(prices, whole) {
	const { opt, sec } = pricing.value
	const targets = whole ? sec.options.flatMap((o) => (o.has_variants ? o.variants || [] : [o])).filter((o) => !o.is_fixed || o === opt) : [opt]
	for (const target of targets) Object.assign(target, { extra_price: prices.extra_price, extra_prices: prices.extra_prices.map((p) => ({ ...p })) })
	pricing.value = null
}

function addSection() {
	props.sections.push({ name: "", section_type: "Component", is_required: true, min_qty: 1, max_qty: 1, paused: false, options: [] })
}

function duplicate(section, index) {
	const copy = JSON.parse(JSON.stringify(section))
	copy.name = freeName(section.name, props.sections)
	props.sections.splice(index + 1, 0, copy)
}

async function removeSection(section, index) {
	if (section.options.length) {
		const sure = await ask({
			title: __("Delete this section?"),
			text: __("{0} and its {1} items leave the combo when you save. To hide it for a while, use Pause.", [section.name || index + 1, section.options.length]),
			choices: [{ value: "delete", label: __("Delete"), danger: true }],
		})
		if (!sure) return
	}
	const at = props.sections.indexOf(section)
	if (at > -1) props.sections.splice(at, 1)
}

async function copySections() {
	const [item] = await pickItems({ title: __("Copy sections from another combo"), hint: __("Choose the combo, then its sections."), kinds: ["combo"], taken: [props.itemCode].filter(Boolean) })
	if (!item) return
	const found = await props.readSections(item.item_code)
	if (found) source.value = { name: item.item_name, sections: found.map((s) => ({ ...s, chosen: true })) }
}

function takeSections() {
	for (const { chosen, ...section } of source.value.sections) if (chosen) props.sections.push({ ...section, name: freeName(section.name, props.sections) })
	source.value = null
}
</script>

<style scoped>
.num{@apply h-9 px-2 rounded-lg border border-gray-300 text-center text-sm font-semibold text-gray-900 focus:ring-2 focus:ring-blue-500}
.chip{@apply px-3 h-8 rounded-full border text-xs font-semibold}
.chip-on{@apply bg-blue-600 border-blue-600 text-white hover:bg-blue-700}
.chip-off{@apply bg-white border-gray-300 text-gray-700 hover:bg-gray-50}
</style>
