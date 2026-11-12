<script setup>
import { useUiStore } from '../../stores/ui'

defineProps({
  padding: { type: String, default: '24px' },
  flush: { type: Boolean, default: false },
})

const ui = useUiStore()
</script>

<template>
  <section
    class="panel"
    :class="{ opaque: ui.glassDisabled }"
    :style="{ padding: flush ? '0' : padding }"
  >
    <slot />
  </section>
</template>

<style scoped>
.panel {
  min-width: 0;
  background: rgba(255, 255, 255, .88);
  border: 1px solid rgba(255, 255, 255, .95);
  border-radius: var(--r-card);
  backdrop-filter: blur(12px);
  box-shadow: var(--shadow-card);
}

.panel.opaque {
  background: var(--surface-flat);
  backdrop-filter: none;
}
</style>
