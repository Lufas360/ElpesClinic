<script setup lang="ts">
import { useEnter } from '../composables/useEnter'

// RAID register v1.0, 04/11: probability × impact per risk; m = materialized
const on = useEnter()
const probs = ['Alta', 'Média', 'Baixa']
const impacts = ['Catastrófico', 'Crítico', 'Marginal']
const exposure = [['crit', 'crit', 'high'], ['crit', 'high', 'med'], ['med', 'med', 'low']] // [impact][prob]
const cells: Record<string, { id: string, m?: boolean }[]> = {
  '0-0': [], '0-1': [], '0-2': [{ id: 'R8' }, { id: 'R17' }],
  '1-0': [{ id: 'R5', m: true }, { id: 'R15' }, { id: 'R20', m: true }],
  '1-1': [{ id: 'R1' }, { id: 'R4', m: true }, { id: 'R6' }, { id: 'R9' }, { id: 'R11', m: true }, { id: 'R19' }],
  '1-2': [{ id: 'R2' }, { id: 'R10' }, { id: 'R14' }, { id: 'R18' }],
  '2-0': [{ id: 'R3', m: true }, { id: 'R7' }, { id: 'R13' }, { id: 'R16' }],
  '2-1': [], '2-2': [{ id: 'R12' }],
}
let n = 0
const order: Record<string, number> = {}
for (const k of Object.keys(cells)) for (const r of cells[k]) order[r.id] = n++
</script>

<template>
  <div class="rm" :class="{ on }">
    <div class="corner muted">Impacto ↓ · Probabilidade →</div>
    <div v-for="p in probs" :key="p" class="colh">{{ p }}</div>
    <template v-for="(imp, i) in impacts" :key="imp">
      <div class="rowh">{{ imp }}</div>
      <div v-for="(p, j) in probs" :key="p" class="cell" :class="exposure[i][j]">
        <span v-for="r in cells[`${i}-${j}`]" :key="r.id" class="risk" :class="{ m: r.m }" :style="{ '--o': order[r.id] }">{{ r.id }}</span>
      </div>
    </template>
  </div>
</template>

<style scoped>
.rm { display: grid; grid-template-columns: 96px repeat(3, 1fr); grid-template-rows: 22px repeat(3, 1fr); gap: 4px; height: 300px; }
.corner { font-size: 9.5px; align-self: end; }
.colh, .rowh { font-family: var(--heading); font-size: 11px; text-transform: uppercase; letter-spacing: .8px; color: var(--muted); display: flex; align-items: center; }
.colh { justify-content: center; }
.cell { border: 1px solid var(--line); display: flex; flex-wrap: wrap; align-content: center; justify-content: center; gap: 6px; padding: 8px; }
.cell.crit { background: #be6c6c1f; border-color: #be6c6c55; }
.cell.high { background: #aa854618; border-color: #aa854650; }
.cell.med { background: var(--wash); }
.cell.low { background: #fff; }
.risk { font-family: var(--heading); font-size: 12px; font-weight: 600; padding: 3px 7px; background: #fff; border: 1px solid var(--line); color: var(--ink); opacity: 0; transform: scale(.4); transition: opacity .3s, transform .35s cubic-bezier(.3,1.6,.5,1); transition-delay: calc(var(--o) * 70ms); }
.on .risk { opacity: 1; transform: scale(1); }
.risk.m { background: var(--missed); color: #fff; border-color: var(--missed); }
.on .risk.m { animation: ring 2s ease-out 2s infinite; }
@keyframes ring { 0% { box-shadow: 0 0 0 0 #be6c6c88; } 70%, 100% { box-shadow: 0 0 0 9px #be6c6c00; } }
</style>
