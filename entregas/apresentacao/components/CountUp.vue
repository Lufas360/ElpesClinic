<script setup lang="ts">
import { ref, watch } from 'vue'
import { useEnter } from '../composables/useEnter'

const props = withDefaults(defineProps<{ to: number, from?: number, decimals?: number, duration?: number, delay?: number, suffix?: string }>(), {
  from: 0, decimals: 0, duration: 1400, delay: 150, suffix: '',
})
const on = useEnter(props.delay)
const value = ref(props.from)
const fmt = (n: number) => n.toLocaleString('pt-PT', { minimumFractionDigits: props.decimals, maximumFractionDigits: props.decimals })

watch(on, (v) => {
  if (!v) { value.value = props.from; return }
  const start = performance.now()
  const tick = (t: number) => {
    const p = Math.min((t - start) / props.duration, 1)
    value.value = props.from + (props.to - props.from) * (1 - (1 - p) ** 3)
    if (p < 1 && on.value) requestAnimationFrame(tick)
  }
  requestAnimationFrame(tick)
}, { immediate: true })
</script>

<template><span class="num">{{ fmt(value) }}{{ suffix }}</span></template>
