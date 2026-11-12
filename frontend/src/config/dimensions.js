// 三个评分维度。
// 必须与后端 app/agent/schemas.py 的 DIMENSIONS 完全一致，否则筛选与图表会缺项。
export const DIMENSIONS = ['专业能力', '表达逻辑', '项目经验']

export const DIMENSION_HINT = {
  专业能力: '技术原理、实现机制、方案取舍',
  表达逻辑: '结构化表达、层次分明、讲得清',
  项目经验: '真实项目、职责边界、量化成果',
}
