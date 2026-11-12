<script setup>
import { RouterLink } from 'vue-router'
</script>

<template>
  <div class="box">
    <p class="code">404</p>
    <p class="text">这个页面不存在</p>
    <RouterLink class="link" to="/login">← 回到登录</RouterLink>
  </div>
</template>

<style scoped>
.box {
  padding: 40px;
  text-align: center;
}

.code {
  font-size: 44px;
  font-weight: 600;
  color: var(--ink-40);
  letter-spacing: .04em;
}

.text {
  margin-top: 8px;
  font-size: 13px;
  color: var(--ink-58);
}

.link {
  display: inline-block;
  margin-top: 20px;
  font-size: 13px;
  color: var(--accent);
}
</style>
