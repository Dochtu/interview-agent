<script setup>
import { RouterLink, useRouter } from 'vue-router'

import BrandLink from '../components/business/BrandLink.vue'
import { adminNav } from '../config/navigation'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()

function logout() {
  auth.logout()
  router.push('/login')
}
</script>

<template>
  <div class="admin">
    <aside class="side">
      <div class="identity">
        <BrandLink to="/admin/overview" />
      </div>

      <nav class="menu" aria-label="管理工作区">
        <RouterLink v-for="item in adminNav" :key="item.key" :to="item.path" class="item">
          {{ item.title }}
        </RouterLink>
      </nav>

      <div class="foot">
        <span class="version">Admin v1.0</span>
        <RouterLink to="/app/start" class="out">应用端</RouterLink>
        <button class="out" type="button" @click="logout">退出</button>
      </div>
    </aside>

    <main class="main">
      <slot />
    </main>
  </div>
</template>

<style scoped>
.admin { min-height: 100dvh; display: grid; grid-template-columns: 220px minmax(0, 1fr); }
.side {
  position: sticky;
  top: 0;
  height: 100dvh;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  padding: 8px 14px 16px;
  background: #fbf4f5;
  border-right: 1px solid var(--line);
}
.identity { padding-inline: 8px; }
.menu { display: grid; gap: 2px; margin-top: 10px; }
.item, .out {
  display: flex;
  align-items: center;
  min-height: 32px;
  padding: 0 10px;
  border-radius: var(--r-btn);
  font-size: 13px;
  color: var(--ink-58);
  white-space: nowrap;
}
.item:hover, .out:hover { color: var(--ink); background: var(--lilac-surface); }
.item.router-link-active { background: var(--accent-wash); color: var(--accent); font-weight: 650; }
.foot { display: flex; align-items: center; gap: 2px; margin-top: auto; padding-top: 12px; }
.version { margin-right: auto; padding-left: 8px; color: var(--ink-40); font-size: 11px; white-space: nowrap; }
.out { font-size: 12px; padding-inline: 8px; }
.main { min-width: 0; padding: 28px 32px 56px; }
</style>
