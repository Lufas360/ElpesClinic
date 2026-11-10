<script setup lang="ts">
import { useEnter } from '../composables/useEnter'

// EVM workbook, status date 04/11/2026 (cumulative hours per week ending Wednesday)
const on = useEnter()
const weeks = ['23/09', '30/09', '07/10', '14/10', '21/10', '28/10', '04/11', '11/11', '18/11', '25/11', '02/12', '09/12', '16/12', '23/12', '30/12', '06/01', '13/01', '20/01', '27/01', '03/02']
const pv = [28.5, 76.1, 125.7, 175.4, 229.3, 305.8, 378.3, 449.0, 519.9, 590.8, 624.2, 657.5, 702.6, 728.3, 753.9, 779.6, 805.3, 808.7, 812.1, 812.1]
const ev = [28.5, 57.6, 92.3, 136.9, 199.5, 243.7, 283.1]
const ac = [28.5, 57.6, 92.3, 136.9, 199.5, 236.9, 276.4]
const W = 760, H = 270, L = 44, T = 10
const x = (i: number) => L + (i / (weeks.length - 1)) * (W - L - 10)
const y = (h: number) => T + (1 - h / 950) * (H - T - 26)
const path = (a: number[]) => a.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ')
const S = 6
</script>

<template>
  <svg :viewBox="`0 0 ${W} ${H}`" class="sc" :class="{ on }">
    <g class="gridlines">
      <g v-for="h in [0, 200, 400, 600, 800]" :key="h">
        <line :x1="L" :x2="W - 10" :y1="y(h)" :y2="y(h)" />
        <text :x="L - 6" :y="y(h) + 3" text-anchor="end">{{ h }}</text>
      </g>
      <text v-for="(w, i) in weeks" v-show="i % 3 === 0 || i === S" :key="w" :x="x(i)" :y="H - 8" text-anchor="middle" :class="{ now: i === S }">{{ w }}</text>
    </g>
    <line class="budget" :x1="L" :x2="W - 10" :y1="y(900)" :y2="y(900)" />
    <text class="budget-t" :x="W - 12" :y="y(900) - 5" text-anchor="end">900 h orçamento</text>
    <path class="pv" :d="path(pv)" pathLength="1" />
    <path class="ev" :d="path(ev)" pathLength="1" />
    <path class="ac" :d="path(ac)" pathLength="1" />
    <g class="status">
      <line :x1="x(S)" :x2="x(S)" :y1="y(950)" :y2="y(0)" />
      <line class="sv" :x1="x(S) + 8" :x2="x(S) + 8" :y1="y(pv[S])" :y2="y(ev[S])" />
      <text :x="x(S) + 14" :y="(y(pv[S]) + y(ev[S])) / 2 + 4" class="sv-t">SV −95 h</text>
      <circle :cx="x(S)" :cy="y(pv[S])" r="4" class="dot-pv" />
      <circle :cx="x(S)" :cy="y(ev[S])" r="4" class="dot-ev" />
    </g>
    <g class="legend" transform="translate(420, 216)">
      <line x1="0" x2="18" y1="0" y2="0" stroke="#899697" /><text x="24" y="4">PV planeado</text>
      <line x1="120" x2="138" y1="0" y2="0" stroke="#168b86" /><text x="144" y="4">EV entregue</text>
      <line x1="240" x2="258" y1="0" y2="0" stroke="#aa8546" /><text x="264" y="4">AC gasto</text>
    </g>
  </svg>
</template>

<style scoped>
.sc { width: 100%; overflow: visible; font-family: var(--heading); }
.gridlines line { stroke: var(--line); stroke-width: 1; }
.gridlines text { font-size: 10px; fill: var(--muted); }
.gridlines text.now { fill: var(--bright); font-weight: 700; }
.budget { stroke: var(--missed); stroke-dasharray: 6 4; stroke-width: 1.3; }
.budget-t { font-size: 10px; fill: var(--missed); }
path { fill: none; stroke-dasharray: 1; stroke-dashoffset: 1; stroke-linecap: round; stroke-linejoin: round; }
.on path { stroke-dashoffset: 0; }
.pv { stroke: var(--inactive); stroke-width: 2; stroke-dasharray: 1; transition: stroke-dashoffset 2.2s ease-in-out; }
.ev { stroke: var(--accent); stroke-width: 3.5; transition: stroke-dashoffset 1.6s ease-out .9s; }
.ac { stroke: var(--pending); stroke-width: 2; transition: stroke-dashoffset 1.6s ease-out 1.1s; }
.status { opacity: 0; transition: opacity .5s 2.4s; }
.on .status { opacity: 1; }
.status > line:first-child { stroke: var(--bright); stroke-dasharray: 2 3; }
.sv { stroke: var(--missed); stroke-width: 2.5; }
.sv-t { font-size: 13px; font-weight: 700; fill: var(--missed); }
.dot-pv { fill: var(--inactive); } .dot-ev { fill: var(--accent); }
.legend text { font-size: 11px; fill: var(--ink); }
.legend line { stroke-width: 3; }
</style>
