<script setup>
import { computed, useId } from 'vue'

// 同一页可能有多个实例，渐变 id 必须唯一，否则只有第一个的材质生效
const uid = useId()
const gid = computed(() => `mark-${uid}`)
const fid = computed(() => `soft-${uid}`)
const ball = computed(() => `ball-${uid}`)
</script>

<template>
  <svg class="mark" viewBox="0 0 300 210" fill="none" aria-hidden="true">
    <defs>
      <!-- 玻璃丝带：白 → 淡紫 → 冷灰，模拟光线穿透 -->
      <linearGradient :id="gid" x1="0" y1="0.2" x2="1" y2="0.9">
        <stop offset="0%" stop-color="#FFFFFF" />
        <stop offset="38%" stop-color="#F8F2F7" />
        <stop offset="72%" stop-color="#E3D6EA" />
        <stop offset="100%" stop-color="#CFC0DE" />
      </linearGradient>

      <filter :id="fid" x="-30%" y="-30%" width="160%" height="160%">
        <feGaussianBlur stdDeviation="2.2" />
      </filter>

      <radialGradient :id="ball" cx="34%" cy="28%" r="78%">
        <stop offset="0%" stop-color="#FFFFFF" />
        <stop offset="62%" stop-color="#F0E8F4" />
        <stop offset="100%" stop-color="#D9CBE3" />
      </radialGradient>
    </defs>

    <!-- 丝带主体：一条粗描边的 S 形曲线，圆头收尾 -->
    <path
      d="M34 158
         C 58 96, 104 70, 134 100
         C 162 128, 142 170, 112 160
         C 84 151, 96 110, 136 99
         C 178 87, 212 122, 244 156"
      :stroke="`url(#${gid})`"
      stroke-width="32"
      stroke-linecap="round"
      fill="none"
    />

    <!-- 顶部高光：细白线偏移一点，制造折面反光 -->
    <path
      d="M34 152
         C 58 92, 104 66, 134 96
         C 160 122, 144 160, 116 154"
      stroke="#FFFFFF"
      stroke-opacity=".78"
      stroke-width="6"
      stroke-linecap="round"
      fill="none"
      :filter="`url(#${fid})`"
    />

    <!-- 悬浮小球 -->
    <circle cx="158" cy="30" r="19" :fill="`url(#${ball})`" />
    <circle cx="151" cy="23" r="5.2" fill="#FFFFFF" fill-opacity=".92" />
  </svg>
</template>

<style scoped>
.mark {
  width: 100%;
  max-width: 300px;
  height: auto;
  filter: drop-shadow(0 26px 44px rgba(120, 96, 130, .22));
}
</style>
