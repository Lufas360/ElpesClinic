<script setup lang="ts">
import { useEnter } from '../composables/useEnter'

// .gates/*/g3-*-r<n>.json: highest review round each checkpoint needed before both G3 reviewers approved
const on = useEnter()
const data = [
  ['43-1', 3], ['43-2', 3], ['43-3', 5], ['43-4', 3], ['43-5', 4], ['43-6', 4], ['43-7', 5], ['43-8', 3], ['43-9', 3],
  ['43-10', 4], ['43-11', 3], ['43-12', 5], ['43-13', 3], ['43-14', 3], ['43-15', 3], ['43-16', 3], ['43-17', 5], ['43-18', 1],
  ['8-1', 2], ['17-1', 2], ['18-1', 1], ['19-1', 2], ['40-2', 1], ['PR17', 3], ['REQ', 2],
] as const
</script>

<template>
  <div class="rc" :class="{ on }">
    <div class="axis muted"><span>5</span><span>4</span><span>3</span><span>2</span><span>1</span></div>
    <div class="bars">
      <div v-for="([k, r], i) in data" :key="k" class="col" :style="{ '--i': i }">
        <div class="stack">
          <span v-for="n in r" :key="n" class="blk" :class="{ last: n === r }" :style="{ '--n': n }" />
        </div>
        <small>{{ k }}</small>
      </div>
    </div>
  </div>
</template>

<style scoped>
.rc { display: flex; gap: 6px; height: 170px; }
.axis { display: flex; flex-direction: column; justify-content: space-between; font-size: 9px; font-family: var(--heading); padding: 0 0 20px; }
.axis span { height: 26px; display: flex; align-items: center; }
.bars { flex: 1; display: flex; gap: 4px; align-items: flex-end; border-bottom: 1px solid var(--line); }
.col { flex: 1; display: flex; flex-direction: column; align-items: center; gap: 3px; }
.stack { display: flex; flex-direction: column-reverse; gap: 3px; width: 100%; }
.blk { height: 26px; background: #be6c6c40; border: 1px solid #be6c6c66; opacity: 0; transform: translateY(-14px); transition: all .3s; transition-delay: calc(var(--i) * 45ms + var(--n) * 110ms); }
.blk.last { background: var(--accent); border-color: var(--accent); }
.on .blk { opacity: 1; transform: none; }
small { font-size: 8.5px; font-family: var(--heading); color: var(--muted); white-space: nowrap; height: 14px; }
</style>
