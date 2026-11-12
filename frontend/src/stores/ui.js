import { ref } from 'vue'
import { defineStore } from 'pinia'

export const useUiStore = defineStore('ui', () => {
  const sidebarCollapsed = ref(false)
  // 玻璃降级开关：低端设备或用户手动关闭时，去掉 backdrop-filter
  const glassDisabled = ref(false)

  function toggleSidebar() {
    sidebarCollapsed.value = !sidebarCollapsed.value
  }

  function setGlassEnabled(enabled) {
    glassDisabled.value = !enabled
    document.documentElement.dataset.glass = enabled ? 'on' : 'off'
  }

  return { sidebarCollapsed, glassDisabled, toggleSidebar, setGlassEnabled }
})
