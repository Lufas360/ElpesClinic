<script setup lang="ts">
import { useEnter } from '../composables/useEnter'

const on = useEnter()
const W = 860
const x = (h: number) => (h / 900) * W
const segs = [
  { from: 0, h: 395, label: 'Produto', sub: '61 tarefas, três pontos', cls: 'prod' },
  { from: 395, h: 417, label: 'Overhead', sub: 'aulas 200 · reuniões 145 · revisão 30 · docs 40', cls: 'ovh' },
  { from: 812, h: 88, label: 'Reserva', sub: '10 %', cls: 'res' },
]
</script>

<template>
  <svg :viewBox="`-10 0 ${W + 20} 176`" class="bb" :class="{ on }">
    <defs>
      <pattern id="hatch" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
        <rect width="7" height="7" fill="#168b8622" />
        <line x1="0" y1="0" x2="0" y2="7" stroke="#168b86" stroke-width="2" opacity=".35" />
      </pattern>
    </defs>
    <g v-for="(s, i) in segs" :key="s.label" class="seg" :class="s.cls" :style="{ '--i': i }">
      <rect :x="x(s.from)" y="40" :width="x(s.h) - 2" height="46" />
      <text :x="x(s.from) + 10" y="69" class="in num">{{ s.h }} h</text>
      <text :x="x(s.from)" y="108" class="lab">{{ s.label }}</text>
      <text :x="x(s.from)" y="124" class="sub">{{ s.sub }}</text>
    </g>
    <g class="ci">
      <line :x1="x(777)" :x2="x(847)" y1="26" y2="26" />
      <line :x1="x(777)" :x2="x(777)" y1="20" y2="32" />
      <line :x1="x(847)" :x2="x(847)" y1="20" y2="32" />
      <text :x="x(812)" y="14" text-anchor="middle">IC 95 %: 777–847 h</text>
    </g>
    <g class="cap">
      <line :x1="x(900)" :x2="x(900)" y1="34" y2="92" />
      <text :x="x(900)" y="150" text-anchor="end" class="num">900 h · orçamento do curso</text>
      <text :x="x(900)" y="166" text-anchor="end" class="num bac">BAC 812 h · plano da equipa</text>
    </g>
  </svg>
</template>

<style scoped>
.bb { width: 100%; overflow: visible; font-family: var(--body); }
.seg rect { transform-box: fill-box; transform-origin: left; transform: scaleX(0); transition: transform .9s cubic-bezier(.3,.7,.2,1); transition-delay: calc(var(--i) * .7s); }
.on .seg rect { transform: scaleX(1); }
.prod rect { fill: var(--accent); }
.ovh rect { fill: url(#hatch); stroke: var(--accent); stroke-width: 1; }
.res rect { fill: #fff; stroke: var(--pending); stroke-dasharray: 4 3; stroke-width: 1.5; }
.seg text { opacity: 0; transition: opacity .4s; transition-delay: calc(var(--i) * .7s + .6s); }
.on .seg text { opacity: 1; }
.in { font-family: var(--heading); font-size: 17px; font-weight: 600; fill: #fff; }
.ovh .in { fill: var(--bright); }
.res .in { fill: var(--pending); font-size: 14px; }
.lab { font-family: var(--heading); font-size: 13px; text-transform: uppercase; fill: var(--ink); }
.sub { font-size: 10.5px; fill: var(--muted); }
.ci, .cap { opacity: 0; transition: opacity .6s 2.4s; }
.on .ci, .on .cap { opacity: 1; }
.ci line { stroke: var(--ink); stroke-width: 1.2; }
.ci text { font-family: var(--heading); font-size: 11px; fill: var(--ink); }
.cap line { stroke: var(--missed); stroke-width: 2; }
.cap text { font-size: 11px; fill: var(--missed); }
.cap .bac { fill: var(--bright); }
</style>
