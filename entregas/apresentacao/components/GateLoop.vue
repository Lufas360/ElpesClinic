<script setup lang="ts">
import { useEnter } from '../composables/useEnter'

const on = useEnter()
const steps = [
  { k: 'Plano', s: 'checkpoints aprovados' },
  { k: 'Testes', s: 'escritos primeiro' },
  { k: 'G1', s: 'comportamento' },
  { k: 'G2', s: 'UI vs referência' },
  { k: 'G3', s: '2 revisores isolados' },
  { k: 'G4', s: 'aprovação humana' },
  { k: 'Merge', s: 'só o maintainer' },
]
</script>

<template>
  <div class="gl" :class="{ on }">
    <svg class="back" viewBox="0 0 880 70" preserveAspectRatio="none">
      <path d="M 630 4 C 630 50, 600 60, 550 60 L 370 60 C 330 60, 314 44, 314 12" />
      <path class="head" d="M 308 20 L 314 10 L 320 20" />
      <text x="460" y="52" text-anchor="middle">falhou? corrige e volta a G1</text>
    </svg>
    <div class="row">
      <template v-for="(s, i) in steps" :key="s.k">
        <div class="step bevel" :class="{ gate: s.k.startsWith('G') }" :style="{ '--i': i }">
          <b>{{ s.k }}</b><small>{{ s.s }}</small>
        </div>
        <span v-if="i < steps.length - 1" class="arrow" :style="{ '--i': i }">›</span>
      </template>
      <span class="token" />
    </div>
  </div>
</template>

<style scoped>
.gl { position: relative; padding-top: 6px; }
.row { position: relative; display: flex; align-items: stretch; gap: 6px; }
.step { flex: 1; padding: 12px 8px; border: 1px solid var(--line); background: #fff; display: flex; flex-direction: column; align-items: center; text-align: center; opacity: 0; transform: translateY(10px); transition: all .45s; transition-delay: calc(var(--i) * .16s); }
.on .step { opacity: 1; transform: none; }
.step b { font-family: var(--heading); font-size: 18px; text-transform: uppercase; color: var(--ink); }
.step small { font-size: 10.5px; color: var(--muted); line-height: 1.25; margin-top: 2px; }
.step.gate { background: linear-gradient(180deg, var(--wash), #fff); border-color: var(--accent); }
.step.gate b { color: var(--bright); }
.arrow { align-self: center; color: var(--accent); font-size: 20px; opacity: 0; transition: opacity .3s; transition-delay: calc(var(--i) * .16s + .2s); }
.on .arrow { opacity: 1; }
.token { position: absolute; top: -7px; left: 0; width: 10px; height: 10px; background: var(--accent); transform: rotate(45deg); opacity: 0; }
.on .token { animation: travel 5s cubic-bezier(.5,0,.5,1) 1.4s infinite; }
@keyframes travel { 0% { left: 4%; opacity: 0; } 8% { opacity: 1; } 85% { left: 94%; opacity: 1; } 100% { left: 94%; opacity: 0; } }
.back { width: 100%; height: 70px; margin-top: 4px; opacity: 0; transition: opacity .6s 1.3s; }
.on .back { opacity: 1; }
.back path { fill: none; stroke: var(--missed); stroke-width: 1.4; stroke-dasharray: 5 4; }
.back .head { stroke-dasharray: none; }
.back text { font-family: var(--heading); font-size: 12px; fill: var(--missed); text-transform: uppercase; letter-spacing: 1px; }
.gl > svg { position: relative; }
</style>
