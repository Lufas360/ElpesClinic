<script setup lang="ts">
import { useEnter } from '../composables/useEnter'

// Status report v1.0 table 1, 04/11
const on = useEnter()
const rows = [
  { k: 'Âmbito', s: 'A', t: 'CR-01 e CR-02 à espera da cliente' },
  { k: 'Prazo', s: 'A', t: 'SPI 0,75' },
  { k: 'Esforço', s: 'G', t: 'CPI 1,02 · reserva 88 h' },
  { k: 'Riscos', s: 'A', t: '5 materializados, todos com ação' },
  { k: 'Cliente', s: 'A', t: 'contas e alojamento em atraso' },
  { k: 'Qualidade e RGPD', s: 'G', t: 'gates + só dados sintéticos' },
]
</script>

<template>
  <div class="rag" :class="{ on }">
    <div v-for="(r, i) in rows" :key="r.k" class="r frame" :style="{ '--i': i }">
      <span class="light" :class="r.s" />
      <div><b>{{ r.k }}</b><small>{{ r.t }}</small></div>
    </div>
  </div>
</template>

<style scoped>
.rag { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
.r { display: flex; align-items: center; gap: 12px; padding: 12px 14px; opacity: 0; transform: scale(.96); transition: all .4s; transition-delay: calc(var(--i) * .12s); }
.on .r { opacity: 1; transform: none; }
.light { width: 14px; height: 14px; border-radius: 50%; flex-shrink: 0; }
.light.G { background: var(--attended); box-shadow: 0 0 0 4px #45957922; }
.light.A { background: var(--pending); box-shadow: 0 0 0 4px #aa854622; }
b { display: block; font-family: var(--heading); text-transform: uppercase; font-size: 13px; }
small { font-size: 11px; color: var(--muted); }
</style>
