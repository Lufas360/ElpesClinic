<script setup lang="ts">
import { useEnter } from '../composables/useEnter'

const on = useEnter()
const events = [
  { d: '23/09', t: 'Reunião cliente', s: 'necessidades' },
  { d: '24/09', t: 'PM nomeado', s: 'repositório e Linear' },
  { d: '08/10', t: 'Requisitos', s: 'semana 1 fechada' },
  { d: '15/10', t: 'CI nos PRs', s: 'verificações automáticas' },
  { d: '24/10', t: 'Estimativas', s: 'três pontos' },
  { d: '29/10', t: 'Decisões', s: 'DEC-01 a DEC-03' },
  { d: '04/11', t: 'Estado', s: 'EVM + RAID' },
]
</script>

<template>
  <div class="tl" :class="{ on }">
    <div class="rail"><div class="fill" /></div>
    <div v-for="(e, i) in events" :key="e.d" class="ev" :style="{ '--i': i, left: `${(i / (events.length - 1)) * 100}%` }">
      <span class="node" />
      <span class="date num">{{ e.d }}</span>
      <span class="title">{{ e.t }}</span>
      <span class="sub">{{ e.s }}</span>
    </div>
  </div>
</template>

<style scoped>
.tl { position: relative; height: 112px; margin: 18px 60px 0; }
.rail { position: absolute; left: 0; right: 0; top: 30px; height: 2px; background: var(--line); }
.fill { height: 100%; background: var(--accent); transform-origin: left; transform: scaleX(0); transition: transform 1.6s cubic-bezier(.4,.1,.2,1); }
.on .fill { transform: scaleX(1); }
.ev { position: absolute; top: 0; transform: translateX(-50%); width: 120px; display: flex; flex-direction: column; align-items: center; text-align: center; opacity: 0; transition: opacity .4s, transform .4s; transition-delay: calc(var(--i) * 0.22s + 0.1s); }
.on .ev { opacity: 1; }
.date { font-size: 12px; color: var(--bright); font-weight: 600; height: 22px; }
.node { position: absolute; top: 25px; width: 12px; height: 12px; background: #fff; border: 2px solid var(--accent); transform: rotate(45deg); }
.on .node { background: var(--accent); transition: background .3s; transition-delay: calc(var(--i) * 0.22s + 0.3s); }
.title { margin-top: 24px; font-family: var(--heading); font-size: 12px; text-transform: uppercase; line-height: 1.2; }
.sub { font-size: 11px; color: var(--muted); }
</style>
