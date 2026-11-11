<script setup lang="ts">
import { useEnter } from '../composables/useEnter'

// Status report table 3: earned value as a share of expected hours (task in progress earns half)
const on = useEnter()
const rows = [
  { k: 'Fase 0–1 · Fundações', p: 75 },
  { k: 'Decisões e acessos', p: 46 },
  { k: 'Fundação e entrada de leads', p: 16 },
  { k: 'Calendário e canais', p: 15 },
  { k: 'Fluxo ligado', p: 0 },
  { k: 'Piloto', p: 0 },
]
</script>

<template>
  <div class="mb" :class="{ on }">
    <div v-for="(r, i) in rows" :key="r.k" class="row" :style="{ '--i': i }">
      <span class="k">{{ r.k }}</span>
      <span class="track"><span class="fill" :style="{ width: `${r.p}%` }" /></span>
      <span class="p num">{{ r.p }}%</span>
    </div>
  </div>
</template>

<style scoped>
.row { display: grid; grid-template-columns: 150px 1fr 38px; align-items: center; gap: 10px; padding: 5px 0; }
.k { font-size: 11.5px; }
.track { height: 9px; background: var(--wash); border: 1px solid var(--line); position: relative; overflow: hidden; }
.fill { position: absolute; inset: 0 auto 0 0; background: var(--accent); transform-origin: left; transform: scaleX(0); transition: transform .9s cubic-bezier(.3,.7,.2,1); transition-delay: calc(var(--i) * .12s); }
.on .fill { transform: scaleX(1); }
.p { font-size: 12px; text-align: right; color: var(--bright); }
</style>
