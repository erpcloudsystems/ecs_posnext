<template>
	<span class="block min-w-0">
		<span class="block text-sm font-semibold text-gray-900 break-words">{{ first || item.item_code }}</span>
		<span class="block text-xs text-gray-600 break-words"><bdi>{{ item.item_code }}</bdi><template v-if="second"> · <bdi>{{ second }}</bdi></template></span>
	</span>
</template>

<script setup>
import { computed } from "vue"
import { useLocale } from "@/composables/useLocale"

// The name in the language of the screen, and under it the code and the other name
const props = defineProps({ item: { type: Object, required: true } })
const { isRTL } = useLocale()
const first = computed(() => (!isRTL.value && props.item.english) || props.item.item_name)
const second = computed(() => (first.value === props.item.item_name ? props.item.english : props.item.item_name))
</script>
