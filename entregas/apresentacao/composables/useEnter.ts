import { onUnmounted, ref, watch } from 'vue'
import { useIsSlideActive } from '@slidev/client'

/** True shortly after the slide becomes active, false when it leaves, so CSS entry animations replay. */
export function useEnter(delay = 80) {
  const active = useIsSlideActive()
  const on = ref(false)
  let timer: ReturnType<typeof setTimeout> | undefined
  watch(active, (v) => {
    clearTimeout(timer)
    if (v) timer = setTimeout(() => (on.value = true), delay)
    else on.value = false
  }, { immediate: true })
  onUnmounted(() => clearTimeout(timer))
  return on
}
