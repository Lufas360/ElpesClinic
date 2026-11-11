<script setup lang="ts">
import { useNav } from '@slidev/client'
const { currentPage, total } = useNav()
</script>

<template>
  <footer v-if="currentPage !== 1 && currentPage !== total" class="deck-footer">
    <img src="/elpes-logo.png" alt="Elpes Clinic" />
    <span>Elpes Lab · PL5 · Gestão de Projetos 2026/27</span>
    <span class="page num">{{ String(currentPage).padStart(2, '0') }} / {{ total }}</span>
  </footer>
</template>

<style scoped>
.deck-footer {
  position: absolute;
  left: 48px;
  right: 48px;
  bottom: 12px;
  display: flex;
  align-items: center;
  gap: 14px;
  font-family: var(--heading);
  font-size: 9.5px;
  letter-spacing: 1.2px;
  text-transform: uppercase;
  color: var(--muted);
  border-top: 1px solid var(--line);
  padding-top: 7px;
}
.deck-footer img { height: 15px; }
.page { margin-left: auto; color: var(--bright); }
</style>
