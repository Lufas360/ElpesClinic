<script setup lang="ts">
defineProps<{ name: string, role?: string }>()
</script>

<template>
  <div class="speaker bevel">
    <span class="dot" />
    <span>{{ name }}</span>
    <small v-if="role">{{ role }}</small>
  </div>
</template>

<style scoped>
.speaker {
  position: absolute;
  top: 22px;
  right: 48px;
  display: flex;
  align-items: center;
  gap: 7px;
  font-family: var(--heading);
  font-size: 11px;
  letter-spacing: 1px;
  text-transform: uppercase;
  color: var(--bright);
  background: var(--wash);
  border: 1px solid var(--line);
  padding: 4px 12px;
}
.dot { width: 6px; height: 6px; background: var(--accent); border-radius: 50%; animation: pulse 1.8s ease-in-out infinite; }
small { color: var(--muted); font-size: 10px; }
@keyframes pulse { 50% { opacity: .3; } }
</style>
