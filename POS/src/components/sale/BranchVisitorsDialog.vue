<template>
	<Dialog v-model="show" :options="{ title: __('Branch Visitors'), size: '5xl' }">
		<template #body-content>
			<!-- Toolbar -->
			<div class="flex flex-wrap items-center gap-2 mb-3">
				<input
					v-model="date"
					type="date"
					class="h-9 px-2 text-sm border border-gray-300 rounded-lg"
					@change="load"
				/>
				<input
					v-model="search"
					type="text"
					:placeholder="__('Search child, parent or mobile...')"
					class="h-9 px-3 text-sm border border-gray-300 rounded-lg flex-1 min-w-[180px]"
				/>
				<button
					type="button"
					class="h-9 px-3 text-xs font-medium text-blue-600 hover:text-blue-800"
					:disabled="loading"
					@click="load"
				>
					{{ loading ? __("Loading...") : __("Refresh") }}
				</button>
			</div>

			<!-- Summary -->
			<div class="flex flex-wrap items-center gap-2 mb-3 text-xs">
				<span v-if="branch" class="px-2 py-1 rounded-lg bg-gray-100 text-gray-700">{{ branch }}</span>
				<span class="px-2 py-1 rounded-lg bg-cyan-50 text-cyan-700 font-semibold">
					{{ __("Entries") }}: {{ totalEntries }}
				</span>
				<span class="px-2 py-1 rounded-lg bg-emerald-50 text-emerald-700 font-semibold">
					{{ __("Visits Used") }}: {{ totalUses }}
				</span>
			</div>

			<div v-if="loading" class="py-10 text-center text-sm text-gray-500">{{ __("Loading...") }}</div>
			<div v-else-if="filtered.length === 0" class="py-10 text-center text-sm text-gray-500">
				{{ visitors.length ? __("No matching visitors") : __("No one has entered this branch on this day") }}
			</div>

			<div v-else class="max-h-[60vh] overflow-auto border border-gray-200 rounded-xl">
				<table class="w-full text-sm">
					<thead class="bg-gray-50 text-xs text-gray-500 sticky top-0">
						<tr>
							<th class="px-3 py-2 text-start">#</th>
							<th class="px-3 py-2 text-start">{{ __("Time") }}</th>
							<th class="px-3 py-2 text-start">{{ __("Child") }}</th>
							<th class="px-3 py-2 text-start">{{ __("Parent") }}</th>
							<th class="px-3 py-2 text-start">{{ __("Mobile") }}</th>
							<th class="px-3 py-2 text-start">{{ __("Ticket") }}</th>
							<th class="px-3 py-2 text-center">{{ __("Uses") }}</th>
							<th class="px-3 py-2 text-start">{{ __("Cashier") }}</th>
						</tr>
					</thead>
					<tbody>
						<tr v-for="(v, i) in filtered" :key="v.log" class="border-t border-gray-100 hover:bg-gray-50">
							<td class="px-3 py-2 text-gray-400">{{ i + 1 }}</td>
							<td class="px-3 py-2 whitespace-nowrap tabular-nums">{{ fmtTime(v.time) }}</td>
							<td class="px-3 py-2">
								<div class="flex items-center gap-2">
									<img
										v-if="v.image && !v._imgError"
										:src="v.image"
										class="w-8 h-8 rounded-full object-cover flex-shrink-0"
										@error="v._imgError = true"
									/>
									<span class="font-semibold text-gray-800">{{ v.child_name || "—" }}</span>
								</div>
							</td>
							<td class="px-3 py-2">{{ v.parent_name || v.parent || "—" }}</td>
							<td class="px-3 py-2 whitespace-nowrap">
								<a v-if="v.parent_mobile" :href="`tel:${v.parent_mobile}`" class="text-blue-600 hover:underline tabular-nums" dir="ltr">
									{{ v.parent_mobile }}
								</a>
								<span v-else class="text-gray-400">—</span>
							</td>
							<td class="px-3 py-2">
								<div class="text-xs text-gray-800">{{ v.item_name || v.item }}</div>
								<div class="text-[11px] text-gray-400" dir="ltr">{{ v.redeem_code || v.ticket }}</div>
							</td>
							<td class="px-3 py-2 text-center font-semibold">{{ v.uses }}</td>
							<td class="px-3 py-2 text-xs text-gray-600">{{ v.cashier_name || v.cashier }}</td>
						</tr>
					</tbody>
				</table>
			</div>
		</template>
		<template #actions>
			<div class="flex justify-end w-full">
				<Button variant="subtle" @click="show = false">{{ __("Close") }}</Button>
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import { Button, Dialog } from "frappe-ui"
import { computed, ref, watch } from "vue"
import { call } from "@/utils/apiWrapper"
import { useToast } from "@/composables/useToast"
import { parseError } from "@/utils/errorHandler"

const props = defineProps({
	modelValue: Boolean,
	posProfile: String,
})

const emit = defineEmits(["update:modelValue"])

const { showError } = useToast()

function todayStr() {
	const d = new Date()
	const pad = (n) => String(n).padStart(2, "0")
	return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

const visitors = ref([])
const branch = ref("")
const totalEntries = ref(0)
const totalUses = ref(0)
const loading = ref(false)
const search = ref("")
const date = ref(todayStr())

const show = computed({
	get: () => props.modelValue,
	set: (val) => emit("update:modelValue", val),
})

const filtered = computed(() => {
	const q = search.value.trim().toLowerCase()
	if (!q) return visitors.value
	return visitors.value.filter((v) =>
		[
			v.child_name,
			v.parent_name,
			v.parent,
			v.parent_mobile,
			v.redeem_code,
			v.ticket,
		]
			.filter(Boolean)
			.some((f) => String(f).toLowerCase().includes(q)),
	)
})

function fmtTime(t) {
	if (!t) return ""
	const [h, m] = String(t).split(":")
	const hh = Number(h)
	const suffix = hh >= 12 ? "PM" : "AM"
	return `${((hh + 11) % 12) + 1}:${m} ${suffix}`
}

async function load() {
	if (!props.posProfile) return
	loading.value = true
	try {
		const res = await call("ecs_posnext.api.tickets.get_branch_visitors", {
			pos_profile: props.posProfile,
			date: date.value || undefined,
		})
		const data = res?.message || res || {}
		visitors.value = (data.visitors || []).map((v) => ({
			...v,
			_imgError: false,
		}))
		branch.value = data.branch || ""
		totalEntries.value = data.total_entries || 0
		totalUses.value = data.total_uses || 0
	} catch (e) {
		console.error("Load branch visitors failed", e)
		showError(parseError(e).message || __("Failed to load visitors"))
		visitors.value = []
	} finally {
		loading.value = false
	}
}

watch(
	() => props.modelValue,
	(open) => {
		if (open) {
			date.value = todayStr()
			search.value = ""
			load()
		}
	},
)
</script>
