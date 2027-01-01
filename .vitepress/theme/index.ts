import DefaultTheme from 'vitepress/theme'
import type { Theme } from 'vitepress'
import { nextTick, onMounted, watch } from 'vue'
import { useRoute } from 'vitepress'
import mediumZoom from 'medium-zoom'
import Layout from './Layout.vue'
import HomePortal from './components/HomePortal.vue'
import './style.css'

export default {
  extends: DefaultTheme,
  Layout,
  enhanceApp({ app }) {
    app.component('HomePortal', HomePortal)
  },
  setup() {
    const route = useRoute()
    let zoomInstance: ReturnType<typeof mediumZoom> | null = null

    const initZoom = () => {
      if (zoomInstance) {
        zoomInstance.detach()
      }
      const isDark = document.documentElement.classList.contains('dark')
      zoomInstance = mediumZoom('.vp-doc img:not(.no-zoom)', {
        background: isDark ? 'rgba(11, 17, 32, 0.9)' : 'rgba(248, 250, 252, 0.92)',
        margin: 28,
      })
    }

    onMounted(() => {
      initZoom()
    })

    watch(
      () => route.path,
      () => nextTick(() => initZoom()),
    )
  },
} satisfies Theme
