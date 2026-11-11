<script setup lang="ts">
defineProps<{ title: string, src: string }>()
</script>

<template>
  <div class="example">
    <aside class="panel frame">
      <div class="head">
        <span class="tag bevel">Exemplo</span>
        <b>{{ title }}</b>
      </div>
      <div class="body"><slot /></div>
      <div class="src">Fonte: {{ src }}</div>
    </aside>
  </div>
</template>

<style scoped>
.example { position: absolute; inset: 0; z-index: 20; background: #ffffffb8; backdrop-filter: blur(1.5px); display: flex; justify-content: flex-end; align-items: center; padding: 18px 36px 40px; }
.panel { width: 56%; max-height: 100%; display: flex; flex-direction: column; background: #fff; box-shadow: 0 18px 50px #183c3c2e; border-color: var(--accent); }
.head { display: flex; align-items: center; gap: 10px; padding: 12px 16px; border-bottom: 1px solid var(--line); background: var(--surface); }
.tag { font-family: var(--heading); font-size: 10px; letter-spacing: 1.2px; text-transform: uppercase; color: #fff; background: linear-gradient(90deg, var(--accent), var(--bright)); padding: 3px 10px; }
.head b { font-family: var(--heading); font-size: 14px; text-transform: uppercase; color: var(--ink); }
.body { padding: 12px 16px; overflow: hidden; font-size: 12px; }
.src { padding: 8px 16px; border-top: 1px solid var(--line); font-size: 10px; color: var(--muted); font-family: var(--heading); letter-spacing: .6px; }
</style>

<style>
/* slide-in instead of the default rise */
.example.slidev-vclick-target { transition: opacity 350ms ease; }
.example.slidev-vclick-target .panel { transition: transform 450ms cubic-bezier(.2,.8,.2,1); }
.example.slidev-vclick-hidden { transform: none; pointer-events: none; }
.example.slidev-vclick-hidden .panel { transform: translateX(60px); }

/* content helpers for example bodies */
.ex-kv { display: grid; grid-template-columns: 118px 1fr; gap: 0; border: 1px solid var(--line); }
.ex-kv > dt, .ex-kv > dd { margin: 0; padding: 5px 9px; border-bottom: 1px solid var(--line); line-height: 1.35; }
.ex-kv > dt { font-family: var(--heading); font-size: 10px; text-transform: uppercase; letter-spacing: .6px; color: var(--muted); background: var(--surface); }
.ex-kv > dd { font-size: 12px; }
.ex-kv > dt:nth-last-child(2), .ex-kv > dd:last-child { border-bottom: 0; }
.ex-kv .hl { color: var(--missed); font-weight: 600; }
.ex-kv .ok { color: var(--bright); font-weight: 600; }
.ex-quote { border-left: 3px solid var(--accent); background: var(--wash); padding: 10px 14px; font-size: 13px; line-height: 1.5; margin-bottom: 10px; }
.ex-quote mark { background: #aa854633; color: var(--ink); padding: 0 2px; }
.ex-code { font-family: ui-monospace, Menlo, monospace; font-size: 11px; line-height: 1.5; background: #183c3c; color: #e6f2f1; padding: 12px 14px; white-space: pre-wrap; margin: 0; }
.ex-code .k { color: #7fd1c9; } .ex-code .s { color: #f0d9a8; } .ex-code .r { color: #f2a7a7; font-weight: 700; }
.ex-card { border: 1px solid var(--line); padding: 12px 14px; }
.ex-card .id { font-family: var(--heading); font-size: 11px; color: var(--muted); }
.ex-card h4 { font-family: var(--body); font-size: 14px; font-weight: 600; margin: 2px 0 8px; color: var(--ink); }
.ex-pills { display: flex; flex-wrap: wrap; gap: 5px; margin-bottom: 10px; }
.ex-pills span { font-size: 10.5px; border: 1px solid var(--line); padding: 1px 7px; background: var(--surface); }
.ex-pills .st { border-color: var(--inactive); }
.ex-label { font-family: var(--heading); font-size: 10px; text-transform: uppercase; letter-spacing: .8px; color: var(--muted); margin: 8px 0 3px; }
.ex-comment { display: flex; gap: 10px; align-items: flex-start; border: 1px solid var(--line); padding: 10px 12px; margin-bottom: 10px; }
.ex-comment .av { width: 28px; height: 28px; display: grid; place-items: center; background: var(--wash); border: 1px solid var(--line); font-family: var(--heading); font-size: 11px; color: var(--bright); flex-shrink: 0; }
.ex-comment small { color: var(--muted); font-size: 10.5px; display: block; }
.ex-comment p { font-size: 16px; font-family: var(--heading); margin-top: 2px; }
.ex-math { font-family: var(--heading); font-size: 13px; line-height: 1.7; }
.ex-math strong { font-size: 15px; }
.ex-check li { list-style: none; padding: 4px 0; font-size: 12px; border-bottom: 1px solid var(--line); }
.ex-check { padding: 0; margin: 0; }
.ex-check b { font-family: var(--heading); color: var(--bright); }
</style>

<style>
/* while an example is open, freeze every animation behind it */
.slidev-page:has(.example:not(.slidev-vclick-hidden)) *:not(.example, .example *) { animation-play-state: paused !important; }
</style>
