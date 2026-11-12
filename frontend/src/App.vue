<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import AdminLayout from './layouts/AdminLayout.vue'
import AppLayout from './layouts/AppLayout.vue'
import AuthLayout from './layouts/AuthLayout.vue'
import BackendNotice from './components/business/BackendNotice.vue'

const route = useRoute()

// 布局由路由 meta.layout 决定，页面组件本身不关心外壳
const LAYOUTS = { auth: AuthLayout, app: AppLayout, admin: AdminLayout }
const layout = computed(() => LAYOUTS[route.meta.layout] || AuthLayout)
</script>

<template>
  <!-- 固定定位，不参与布局流，三种布局都能看到断线提示 -->
  <BackendNotice />
  <component :is="layout">
    <RouterView v-slot="{ Component }">
      <!-- 切换路由时淡入淡出，mode="out-in" 保证不会同时渲染两个页面 -->
      <Transition name="page" mode="out-in">
        <component :is="Component" :key="route.path" />
      </Transition>
    </RouterView>
  </component>
</template>
