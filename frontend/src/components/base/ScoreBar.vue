<script setup>
defineProps({
  label: { type: String, default: '' },
  value: { type: Number, default: 0 },
  max: { type: Number, default: 100 },
  hint: { type: String, default: '' },
})
</script>

<template>
  <div class="score">
    <div class="head">
      <span class="label">{{ label }}</span>
      <span class="value num">{{ value }}<em>/{{ max }}</em></span>
    </div>

    <div class="track">
      <div class="fill" :style="{ width: `${Math.min(100, (value / max) * 100)}%` }" />
    </div>

    <p v-if="hint" class="hint">{{ hint }}</p>
  </div>
</template>

<style scoped>
.score {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
}

.label {
  font-size: 13px;
  color: var(--ink-72);
}

.value {
  font-size: 15px;
  font-weight: 600;
  color: var(--accent);
}

.value em {
  font-size: 11px;
  font-style: normal;
  font-weight: 400;
  color: var(--ink-40);
  margin-left: 2px;
}

.track {
  height: 6px;
  border-radius: 999px;
  background: rgba(42, 36, 56, .08);
  overflow: hidden;
}

.fill {
  height: 100%;
  border-radius: 999px;
  background: var(--accent);
  transition: width .5s ease;
}

.hint {
  font-size: 11px;
  color: var(--ink-40);
}
</style>
