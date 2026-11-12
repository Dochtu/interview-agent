<script setup>
defineProps({
  loading: { type: Boolean, default: false },
  empty: { type: Boolean, default: false },
  emptyText: { type: String, default: '暂无数据' },
  columns: { type: Array, default: () => [] },
  rows: { type: Array, default: () => [] },
  rowKey: { type: String, default: 'id' },
})
</script>

<template>
  <div class="wrap" tabindex="0" role="region" aria-label="数据表格，可横向滚动查看">
    <table>
      <thead>
        <tr>
          <th
            v-for="col in columns"
            :key="col.key"
            scope="col"
            :style="{ width: col.width, textAlign: col.align || 'left' }"
          >
            {{ col.title }}
          </th>
        </tr>
      </thead>

      <tbody v-if="!loading && !empty">
        <tr v-for="row in rows" :key="row[rowKey]">
          <td
            v-for="col in columns"
            :key="col.key"
            :style="{ textAlign: col.align || 'left' }"
          >
            <!-- 单元格可自定义，默认取原始字段 -->
            <slot :name="`cell-${col.key}`" :row="row">
              {{ row[col.key] ?? '—' }}
            </slot>
          </td>
        </tr>
      </tbody>
    </table>

    <!-- 骨架屏：加载时占位，避免表格高度塌陷后弹跳 -->
    <div v-if="loading" class="skeleton">
      <div v-for="i in 4" :key="i" class="line" />
    </div>

    <div v-if="!loading && empty" class="empty">{{ emptyText }}</div>
  </div>
</template>

<style scoped>
.wrap {
  width: 100%;
  overflow-x: auto;
  border-radius: inherit;
}

table {
  width: 100%;
  min-width: 520px;
  border-collapse: collapse;
  font-size: 13px;
}

th {
  padding: 10px 12px;
  font-size: 12px;
  font-weight: 650;
  color: var(--ink-58);
  text-align: left;
  white-space: nowrap;
  border-bottom: 1px solid var(--line);
  background: var(--surface);
}

td {
  padding: 12px;
  color: var(--ink-72);
  border-bottom: 1px solid var(--line);
  /* 数字列不抖 */
  font-variant-numeric: tabular-nums;
}

tbody tr:hover td {
  background: var(--lilac-surface);
}

tbody tr:last-child td { border-bottom: 0; }

.skeleton {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px 12px;
}

.line {
  height: 12px;
  border-radius: 4px;
  background: linear-gradient(90deg, rgba(42, 36, 56, .06), rgba(42, 36, 56, .12), rgba(42, 36, 56, .06));
  background-size: 200% 100%;
  animation: shimmer 1.2s linear infinite;
}

@keyframes shimmer {
  to {
    background-position: -200% 0;
  }
}

.empty {
  padding: 36px 0;
  text-align: center;
  font-size: 12px;
  color: var(--ink-40);
}
</style>
