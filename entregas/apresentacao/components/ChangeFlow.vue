<script setup lang="ts">
import { useEnter } from '../composables/useEnter'

const on = useEnter()
const steps = [
  { k: 'Pedido', t: 'A cliente pede leads da Meta e campanhas de Instagram', c: 'idea' },
  { k: 'Gatilho', t: 'R5 · scope creep dispara (SoW §5.4)', c: 'trig' },
  { k: 'Registo', t: 'CR-01 e CR-02 no change log', c: 'reg' },
  { k: 'Avaliação', t: 'Impacto alto: > 40 h, altera objetivos', c: 'ass' },
  { k: 'Decisão', t: 'Project Owner (a cliente) decide até 18/11', c: 'dec' },
]
</script>

<template>
  <div class="cf" :class="{ on }">
    <div v-for="(s, i) in steps" :key="s.k" class="st frame" :class="s.c" :style="{ '--i': i }">
      <span class="n num">0{{ i + 1 }}</span>
      <b>{{ s.k }}</b>
      <p>{{ s.t }}</p>
    </div>
  </div>
</template>

<style scoped>
.cf { display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; }
.st { padding: 12px 12px 14px; opacity: 0; transform: translateX(-12px); transition: all .45s; transition-delay: calc(var(--i) * .35s); }
.on .st { opacity: 1; transform: none; }
.n { font-size: 11px; color: var(--muted); }
b { display: block; font-family: var(--heading); text-transform: uppercase; font-size: 14px; margin: 2px 0 4px; color: var(--ink); }
p { font-size: 11.5px; line-height: 1.35; color: var(--muted); }
.trig { border-color: #be6c6c66; background: #be6c6c0d; }
.trig b { color: var(--missed); }
.dec { border-color: var(--accent); background: var(--wash); }
.dec b { color: var(--bright); }
</style>
