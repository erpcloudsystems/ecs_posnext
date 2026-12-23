<template>
	<button type="button" class="inline-flex items-center gap-1.5 px-2.5 h-8 rounded-lg border text-xs font-semibold whitespace-nowrap disabled:opacity-40 disabled:cursor-not-allowed" :class="tone">
		<FeatherIcon v-if="icon" :name="icon" class="w-4 h-4 flex-shrink-0"/><slot/>
	</button>
</template>

<script setup>
import { FeatherIcon } from "frappe-ui"
import { computed } from "vue"

const props = defineProps({ icon: String, danger: Boolean, active: Boolean, primary: Boolean })
const tone = computed(() => {
	if (props.active) return "bg-amber-500 border-amber-500 text-white hover:bg-amber-600"
	if (props.primary) return "bg-blue-600 border-blue-600 text-white hover:bg-blue-700"
	if (props.danger) return "bg-white border-gray-300 text-red-700 hover:bg-red-50 hover:border-red-300"
	return "bg-white border-gray-300 text-gray-800 hover:bg-gray-50"
})
</script>
