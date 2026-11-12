<script setup>
import { onMounted, ref } from 'vue'

import * as adminApi from '../../api/admin'
import { errorMessage } from '../../api/client'
import DataTable from '../../components/base/DataTable.vue'
import GlassPanel from '../../components/base/GlassPanel.vue'
import PageHeader from '../../components/base/PageHeader.vue'
import ScoreBar from '../../components/base/ScoreBar.vue'
import { DIMENSION_HINT } from '../../config/dimensions'

const stats = ref(null)
const dims = ref([])
const weakest = ref('')
const weakQuestions = ref([])
const loading = ref(true)
const message = ref('')

const columns = [
  { key: 'question_text', title: '题目' },
  { key: 'dimension', title: '维度', width: '100px' },
  { key: 'avg_score', title: '均分', width: '80px', align: 'right' },
  { key: 'samples', title: '样本', width: '80px', align: 'right' },
]

async function load() {
  loading.value = true
  message.value = ''
  try {
    const [o, d, w] = await Promise.all([
      adminApi.overview(),
      adminApi.dimensions(),
      adminApi.weakQuestions(5),
    ])
    stats.value = o.data
    dims.value = d.data.dimensions || []
    weakest.value = d.data.weakest || ''
    weakQuestions.value = w.data || []
  } catch (error) {
    message.value = errorMessage(error, '统计数据加载失败')
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader title="概览" subtitle="候选人、面试场次与评分分布。">
      <template #actions>
        <button class="btn-pill" @click="load">刷新</button>
      </template>
    </PageHeader>

    <p v-if="message" class="alert">{{ message }}</p>

    <div class="cards">
      <GlassPanel class="metric" padding="20px">
        <p class="label">注册候选人</p>
        <p class="value num">{{ stats?.registered_candidates ?? '—' }}</p>
        <p class="foot">实际面过试：{{ stats?.active_candidates ?? '—' }} 人</p>
      </GlassPanel>

      <GlassPanel class="metric" padding="20px">
        <p class="label">面试场次</p>
        <p class="value num">{{ stats?.sessions ?? '—' }}</p>
        <p class="foot">已完成 {{ stats?.finished ?? '—' }} 场</p>
      </GlassPanel>

      <GlassPanel class="metric" padding="20px">
        <p class="label">完成率</p>
        <p class="value num">{{ stats ? stats.finish_rate : '—' }}<em>%</em></p>
        <p class="foot">出报告 {{ stats?.reported_sessions ?? '—' }} 场</p>
      </GlassPanel>

      <GlassPanel class="metric" padding="20px">
        <p class="label">平均总分</p>
        <p class="value num">{{ stats?.avg_total_score ?? '—' }}</p>
        <p class="foot">样本 {{ stats?.avg_total_samples ?? 0 }} 场</p>
      </GlassPanel>
    </div>

    <div class="grid">
      <GlassPanel padding="24px">
        <div class="panel-head">
          <h2>维度平均分</h2>
          <span v-if="weakest" class="weakest">最弱：{{ weakest }}</span>
        </div>

        <div v-if="dims.length" class="bars">
          <ScoreBar
            v-for="d in dims"
            :key="d.dimension"
            :label="d.dimension"
            :value="d.avg_score"
            :hint="`${DIMENSION_HINT[d.dimension] || ''}　样本 ${d.samples} 次`"
          />
        </div>
        <p v-else class="empty">暂无评分数据</p>
      </GlassPanel>

      <GlassPanel padding="10px 16px">
        <div class="panel-head inset">
          <h2>最容易失分的题目</h2>
        </div>
        <DataTable
          :columns="columns"
          :rows="weakQuestions"
          :loading="loading"
          :empty="!loading && weakQuestions.length === 0"
          empty-text="还没有足够的评分样本"
        >
          <template #cell-question_text="{ row }">
            <span class="q">{{ row.question_text }}</span>
          </template>
          <template #cell-avg_score="{ row }">
            <span class="score">{{ row.avg_score }}</span>
          </template>
        </DataTable>
      </GlassPanel>
    </div>
  </div>
</template>

<style scoped>
.alert {
  margin-bottom: 14px;
  padding: 8px 10px;
  font-size: 12px;
  color: var(--danger);
  background: rgba(154, 68, 72, .08);
  border-radius: var(--r-input);
}

.cards {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
  margin-bottom: 20px;
}

@media (max-width: 980px) {
  .cards {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

.label {
  font-size: 12px;
  color: var(--ink-58);
}

.value {
  margin-top: 10px;
  font-size: 30px;
  font-weight: 600;
  line-height: 1;
  color: var(--ink);
  letter-spacing: -.02em;
}

.value em {
  font-size: 14px;
  font-style: normal;
  font-weight: 400;
  color: var(--ink-40);
  margin-left: 2px;
}

.foot {
  margin-top: 10px;
  font-size: 11px;
  color: var(--ink-40);
}

.grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.2fr);
  gap: 20px;
  align-items: start;
}

@media (max-width: 980px) {
  .grid {
    grid-template-columns: minmax(0, 1fr);
  }
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 18px;
}

.panel-head.inset {
  padding: 14px 4px 0;
  margin-bottom: 6px;
}

h2 {
  font-size: 15px;
  font-weight: 600;
}

.weakest {
  font-size: 11px;
  color: var(--warn);
  background: rgba(138, 106, 47, .1);
  padding: 3px 8px;
  border-radius: 999px;
}

.bars {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.empty {
  padding: 28px 0;
  text-align: center;
  font-size: 12px;
  color: var(--ink-40);
}

.q {
  display: block;
  max-width: 320px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.score {
  color: var(--warn);
  font-weight: 500;
}
</style>
