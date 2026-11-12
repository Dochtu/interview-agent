<script setup>
import portrait from '../../assets/interviewer.jpg'

defineProps({
  compact: { type: Boolean, default: false },
})
</script>

<template>
  <div class="identity" :class="{ compact }">
    <img class="portrait" :src="portrait" alt="" width="56" height="56" />
    <div>
      <p class="name">林宁<span v-if="compact" class="visually-hidden">，AI 技术面试官</span></p>
      <p v-if="!compact" class="role">AI 技术面试官</p>
    </div>
  </div>
</template>

<style scoped>
.identity {
  display: flex;
  align-items: center;
  gap: 10px;
}
.portrait {
  width: 56px;
  height: 56px;
  flex: none;
  object-fit: cover;
  border: 1px solid var(--surface-strong);
  border-radius: var(--r-card);
  background: var(--accent-wash);
}
.name { font-size: 15px; font-weight: 650; }
.role { margin-top: 2px; color: var(--ink-58); font-size: 12px; white-space: nowrap; }
.compact { gap: 6px; }
.compact .portrait { width: 26px; height: 26px; border-radius: 50%; }
.compact .name { color: var(--accent); font-size: 12px; }
</style>
