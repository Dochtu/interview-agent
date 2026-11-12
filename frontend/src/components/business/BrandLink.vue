<script setup>
import { RouterLink } from 'vue-router'

defineProps({ to: { type: String, required: true } })
</script>

<template>
  <RouterLink :to="to" class="brand">
    <span class="mark" aria-hidden="true" />
    <span>面试 Agent</span>
  </RouterLink>
</template>

<style scoped>
.brand { display: inline-flex; align-items: center; gap: 8px; min-height: 44px; font-size: 13px; font-weight: 500; white-space: nowrap; }
.mark {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: linear-gradient(135deg, #fff 0%, #cdbfe2 55%, #b7a6d4 100%);
  box-shadow: inset 0 -2px 4px rgba(90, 70, 110, .18);
}
</style>
