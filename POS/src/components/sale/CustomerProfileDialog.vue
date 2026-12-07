<template>
	<Dialog v-model="show" :options="{ title: __('Customer Profile'), size: 'md' }">
		<template #body-content>
			<div v-if="loading" class="py-8 text-center text-sm text-gray-500">{{ __("Loading...") }}</div>
			<div v-else-if="!profile" class="py-8 text-center text-sm text-gray-500">{{ __("No profile data") }}</div>
			<div v-else class="py-2 space-y-4">
				<div>
					<p class="text-sm font-semibold text-gray-900">{{ profile.customer_name }}</p>
					<p v-if="profile.mobile_no" class="text-xs text-gray-500" dir="ltr">{{ profile.mobile_no }}</p>
				</div>
				<div class="flex items-center justify-between text-sm">
					<span class="text-gray-600">{{ __("Parent Birthday") }}</span>
					<span class="font-medium text-gray-900">{{ parentBirthday }}</span>
				</div>
				<div class="flex items-center justify-between text-sm">
					<span class="text-gray-600">{{ __("Number of Kids") }}</span>
					<span class="font-medium text-gray-900">{{ profile.kids_count }}</span>
				</div>
				<div>
					<p class="text-xs font-medium text-gray-600 mb-1">{{ __("Kids") }}</p>
					<p v-if="!profile.kids.length" class="text-sm text-gray-400">{{ __("No kids registered") }}</p>
					<table v-else class="w-full text-sm border border-gray-200 rounded-lg">
						<thead class="bg-gray-50 text-xs text-gray-500">
							<tr>
								<th class="px-3 py-2 text-start">{{ __("Name") }}</th>
								<th class="px-3 py-2 text-start">{{ __("Birthday") }}</th>
							</tr>
						</thead>
						<tbody>
							<tr v-for="(k, i) in profile.kids" :key="i" class="border-t border-gray-100">
								<td class="px-3 py-2">{{ k.name || "—" }}</td>
								<td class="px-3 py-2 tabular-nums">{{ k.dob || "—" }}</td>
							</tr>
						</tbody>
					</table>
				</div>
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
	customer: String,
})
const emit = defineEmits(["update:modelValue"])
const { showError } = useToast()

const profile = ref(null)
const loading = ref(false)

const show = computed({
	get: () => props.modelValue,
	set: (val) => emit("update:modelValue", val),
})

const parentBirthday = computed(() => {
	const p = profile.value
	if (!p) return "—"
	if (p.parent_birthday) return p.parent_birthday
	if (p.birth_day && p.birth_month) return `${p.birth_day} / ${p.birth_month}`
	return "—"
})

async function load() {
	if (!props.customer) return
	loading.value = true
	profile.value = null
	try {
		const res = await call("ecs_posnext.api.customers.get_customer_profile", {
			customer: props.customer,
		})
		profile.value = res?.message || res || null
	} catch (e) {
		console.error("Load customer profile failed", e)
		showError(parseError(e).message || __("Failed to load customer profile"))
	} finally {
		loading.value = false
	}
}

watch(
	() => props.modelValue,
	(open) => {
		if (open) load()
	},
)
</script>
