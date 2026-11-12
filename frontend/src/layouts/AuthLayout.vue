<script setup>
import { RouterLink } from 'vue-router'

import GlassMark from '../components/business/GlassMark.vue'
</script>

<template>
  <div class="login">
    <div class="ambient" aria-hidden="true">
      <span class="blob b1" />
      <span class="blob b2" />
      <span class="blob b3" />
    </div>

    <header class="topbar">
      <RouterLink to="/login" class="brand">
        <span class="logo" />
        面试 Agent
      </RouterLink>
      <nav class="nav">
        <a href="#" @click.prevent>帮助中心</a>
        <a class="outline" href="#" @click.prevent>关于我们</a>
      </nav>
    </header>

    <main class="stage">
      <section class="hero">
        <GlassMark class="art" />
        <p class="eyebrow rise">AI INTERVIEW AGENT</p>
        <h1 class="headline rise">让每一次面试<br />都有回响</h1>
        <p class="desc rise">
          结构化追问、实时维度评分、可复盘的面试报告——把练习沉淀成能在真实面试里调用的经验。
        </p>
        <ul class="chips rise">
          <li>流程提问</li>
          <li>三维评分</li>
          <li>24h 复盘报告</li>
        </ul>
      </section>

      <section class="card-wrap rise">
        <slot />
      </section>
    </main>
  </div>
</template>

<style scoped>
.login {
  --ink: #2a2438;
  --ink-72: rgba(42, 36, 56, .78);
  --ink-58: rgba(42, 36, 56, .60);
  --ink-40: rgba(42, 36, 56, .42);
  --action: #1f1b26;
  --focus: #6e5c9e;
  --warn: #8a6a2f;
  --warn-wash: #f7eedd;
  --danger: #9a4448;
  --danger-wash: #f8e9e9;
  --r-input: 6px;
  position: relative;
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  font-family: 'Inter', ui-sans-serif, system-ui, -apple-system, 'PingFang SC',
    'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
  line-height: normal;
  color: var(--ink);
  background: linear-gradient(180deg, #e9e7ee 0%, #c9c3d6 9%, #b3a3da 21%, #c9b6de 35%,
    #d5bfcb 49%, #dbbdc0 63%, #e5c2ab 79%, #f3c994 100%);
}

.ambient {
  position: absolute;
  inset: 0;
  overflow: hidden;
  pointer-events: none;
}

.blob {
  position: absolute;
  border-radius: 50%;
  filter: blur(70px);
  will-change: transform;
}

.b1 {
  width: 520px;
  height: 420px;
  left: -8%;
  top: 2%;
  background: radial-gradient(circle at 40% 40%, rgba(255, 255, 255, .85), rgba(214, 200, 236, .45) 60%, transparent 72%);
  animation: drift-a 16s ease-in-out infinite;
}

.b2 {
  width: 640px;
  height: 460px;
  right: -10%;
  top: 24%;
  background: radial-gradient(circle at 55% 45%, rgba(255, 246, 238, .9), rgba(246, 214, 196, .42) 62%, transparent 74%);
  animation: drift-b 21s ease-in-out infinite;
}

.b3 {
  width: 560px;
  height: 380px;
  left: 18%;
  bottom: -12%;
  background: radial-gradient(circle at 50% 50%, rgba(255, 236, 214, .85), rgba(248, 220, 190, .35) 60%, transparent 72%);
  animation: drift-a 26s ease-in-out infinite reverse;
}

.topbar {
  position: relative;
  z-index: 2;
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 64px;
  padding: 0 40px;
}

.brand, .nav { display: flex; align-items: center; }
.brand { gap: 8px; font-size: 13px; font-weight: 500; }
.nav { gap: 18px; font-size: 12px; color: var(--ink-72); }
.nav a:hover { color: var(--ink); }

.logo {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: linear-gradient(135deg, #fff 0%, #cdbfe2 55%, #b7a6d4 100%);
  box-shadow: inset 0 -2px 4px rgba(90, 70, 110, .18);
}

.outline { padding: 6px 14px; border: 1px solid rgba(42, 36, 56, .22); border-radius: var(--r-pill); }
.outline:hover { border-color: rgba(42, 36, 56, .4); }

.stage {
  position: relative;
  z-index: 2;
  flex: 1;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(380px, 440px);
  align-items: center;
  gap: 60px;
  padding: 0 96px 40px 80px;
  max-width: 1440px;
  width: 100%;
  margin: 0 auto;
}

.hero { max-width: 520px; }
.art { margin-left: -12px; margin-bottom: 28px; animation: float 7.5s ease-in-out infinite; }
.eyebrow { font-size: 11px; letter-spacing: .28em; color: var(--ink-58); animation-delay: .12s; }
.headline { margin-top: 14px; font-size: 46px; line-height: 1.24; font-weight: 600; letter-spacing: .01em; color: #2c2536; animation-delay: .18s; }
.desc { margin-top: 20px; max-width: 430px; font-size: 13px; line-height: 1.9; color: var(--ink-58); animation-delay: .24s; }
.chips { margin-top: 26px; display: flex; gap: 10px; flex-wrap: wrap; animation-delay: .3s; }
.chips li {
  padding: 6px 14px;
  font-size: 11px;
  color: var(--ink-72);
  background: rgba(255, 248, 240, .62);
  border: 1px solid rgba(255, 255, 255, .78);
  border-radius: var(--r-pill);
  backdrop-filter: blur(8px);
}

.card-wrap { display: flex; justify-content: flex-end; animation-delay: .16s; }
.rise { animation-name: rise; animation-duration: .55s; animation-timing-function: var(--ease-out); animation-fill-mode: both; }

@keyframes rise {
  from { opacity: 0; transform: translateY(12px); }
  to { opacity: 1; transform: translateY(0); }
}

@keyframes float {
  0%, 100% { transform: translate3d(0, 0, 0) rotate(0); }
  50% { transform: translate3d(0, -14px, 0) rotate(-1.8deg); }
}

@keyframes drift-a {
  0%, 100% { transform: translate3d(0, 0, 0) scale(1); }
  50% { transform: translate3d(46px, -26px, 0) scale(1.09); }
}

@keyframes drift-b {
  0%, 100% { transform: translate3d(0, 0, 0) scale(1); }
  50% { transform: translate3d(-52px, 26px, 0) scale(1.12); }
}

@media (max-width: 1024px) {
  .stage { grid-template-columns: 1fr; gap: 36px; padding: 0 32px 32px; }
  .headline { font-size: 34px; }
  .art { display: none; }
  .card-wrap { justify-content: stretch; }
}

@media (prefers-reduced-motion: reduce) {
  .rise, .art, .blob { animation: none; }
}
</style>
