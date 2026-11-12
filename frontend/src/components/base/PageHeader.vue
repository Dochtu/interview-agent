<script setup>
defineProps({
  title: { type: String, default: '' },
  subtitle: { type: String, default: '' },
  meta: { type: String, default: '' },
})
</script>

<template>
  <header class="head">
    <div class="left">
      <h1>{{ title }}</h1>
      <p v-if="subtitle" class="sub">{{ subtitle }}</p>
      <p v-else-if="meta" class="sub">{{ meta }}</p>
    </div>
    <div class="actions">
      <slot name="actions" />
    </div>
  </header>
</template>

<style scoped>
.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}

h1 {
  font-size: 16px;
  font-weight: 650;
  line-height: 1.3;
  color: var(--ink);
}

.sub {
  margin-top: 4px;
  font-size: 12px;
  color: var(--ink-58);
  line-height: 1.6;
}

.actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.actions:empty { display: none; }
</style>
