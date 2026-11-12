<script setup>
import { computed } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import BrandLink from '../components/business/BrandLink.vue'
import { appNav } from '../config/navigation'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const wide = computed(() => Boolean(route.meta.wide))
const history = appNav.find((item) => item.key === 'history')

function logout() {
  auth.logout()
  router.push('/login')
}
</script>

<template>
  <div class="app">
    <header class="topbar">
      <div class="top-inner">
        <BrandLink to="/app/start" />
        <nav class="navigation" aria-label="练习工作区">
          <RouterLink :to="history.path" class="nav-link">
            {{ history.title }}
          </RouterLink>
          <button class="exit" type="button" @click="logout">退出</button>
        </nav>
      </div>
    </header>

    <main class="content" :class="{ wide }">
      <slot />
    </main>
  </div>
</template>

<style scoped>
.app { min-height: 100dvh; }
.top-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  min-height: 52px;
  padding-inline: 32px;
}
.navigation { display: flex; align-items: center; gap: 4px; }
.nav-link, .exit {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 44px;
  padding-inline: 8px;
  border-radius: var(--r-btn);
  color: var(--ink-58);
  font-size: 12px;
  white-space: nowrap;
}
.nav-link:hover, .exit:hover { background: var(--lilac-surface); color: var(--ink); }
.nav-link.router-link-active { background: var(--accent-wash); color: var(--accent); font-weight: 650; }
.content { width: min(100%, 940px); margin-inline: auto; padding: 8px 24px 64px; }
.content.wide { width: min(100%, 1320px); padding-inline: 32px; }
@media (max-width: 1180px) {
  .content.wide { padding-inline: 20px; }
}
</style>
