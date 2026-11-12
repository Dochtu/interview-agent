<script setup>
defineProps({
  variant: { type: String, default: 'solid' }, // solid | ghost | glass
  size: { type: String, default: 'md' }, // md | sm
  loading: { type: Boolean, default: false },
  block: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
})
</script>

<template>
  <button
    :class="['btn', `btn-${variant}`, `btn-${size}`, { block, loading }]"
    :disabled="disabled || loading"
    :aria-busy="loading || undefined"
    type="button"
  >
    <span v-if="loading" class="spinner" aria-hidden="true" />
    <slot />
  </button>
</template>

<style scoped>
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 36px;
  padding: 0 16px;
  border-radius: var(--r-pill);
  font-size: 13px;
  font-weight: 500;
  white-space: nowrap;
  transition: opacity .15s, background .15s, border-color .15s;
}

.btn.block {
  width: 100%;
}

.btn-sm {
  min-height: 30px;
  padding: 0 10px;
  font-size: 12px;
}

.btn-solid {
  background: var(--action);
  color: #fff;
}

.btn-solid:hover:not(:disabled) {
  opacity: .86;
}

.btn-ghost {
  background: transparent;
  color: var(--ink-72);
  border: 1px solid var(--line-strong);
}

.btn-ghost:hover:not(:disabled) {
  color: var(--ink);
  border-color: var(--ink-40);
}

.btn-glass {
  background: var(--surface);
  color: var(--ink);
  border: 1px solid var(--line);
}

.btn-glass:hover:not(:disabled) {
  background: var(--lilac-surface);
}

.btn:disabled {
  opacity: .45;
  cursor: not-allowed;
}

.spinner {
  width: 13px;
  height: 13px;
  border: 1.5px solid currentColor;
  border-top-color: transparent;
  border-radius: 50%;
  animation: spin .7s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
