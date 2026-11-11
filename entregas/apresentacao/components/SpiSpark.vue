<script setup lang="ts">
import { useEnter } from '../composables/useEnter'

const on = useEnter(300)
const spi = [1, 0.757, 0.734, 0.780, 0.870, 0.797, 0.748]
const labels = ['23/09', '30/09', '07/10', '14/10', '21/10', '28/10', '04/11']
const W = 260, H = 70
const x = (i: number) => 6 + (i / (spi.length - 1)) * (W - 12)
const y = (v: number) => 6 + (1.05 - v) / 0.4 * (H - 18)
const d = spi.map((v, i) => `${i ? 'L' : 'M'}${x(i)},${y(v)}`).join(' ')
</script>

<template>
  <svg :viewBox="`0 0 ${W} ${H}`" class="sp" :class="{ on }">
    <line :x1="0" :x2="W" :y1="y(1)" :y2="y(1)" class="one" />
    <text :x="W" :y="y(1) - 3" text-anchor="end" class="t">SPI = 1</text>
    <path :d="d" pathLength="1" />
    <circle v-for="(v, i) in spi" :key="i" :cx="x(i)" :cy="y(v)" r="2.6" :style="{ '--i': i }" />
    <text :x="x(0)" :y="H - 1" class="t">{{ labels[0] }}</text>
    <text :x="x(6)" :y="H - 1" text-anchor="end" class="t">{{ labels[6] }}</text>
  </svg>
</template>

<style scoped>
.sp { width: 100%; overflow: visible; }
.one { stroke: var(--line); stroke-dasharray: 3 3; }
.t { font-family: var(--heading); font-size: 9px; fill: var(--muted); }
path { fill: none; stroke: var(--missed); stroke-width: 2; stroke-dasharray: 1; stroke-dashoffset: 1; transition: stroke-dashoffset 1.4s ease-out; }
.on path { stroke-dashoffset: 0; }
circle { fill: var(--missed); opacity: 0; transition: opacity .2s; transition-delay: calc(var(--i) * .2s); }
.on circle { opacity: 1; }
</style>
