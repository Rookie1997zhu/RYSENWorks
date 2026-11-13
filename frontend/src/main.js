import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'

import App from './App.vue'
import router from './router'
import i18n from './i18n'
import './styles.css'
import { ACCESS_KEY, useAuthStore } from './stores/auth'
import { analyticsEventBatchCreateApi } from './api'
import { installTracker } from './utils/tracker'

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.use(i18n)
app.use(ElementPlus)

const auth = useAuthStore()
installTracker({
  app,
  router,
  getUser: () => auth.user,
  getToken: () => auth.accessToken,
  send: analyticsEventBatchCreateApi,
})

window.addEventListener('storage', (event) => {
  if (event.key !== ACCESS_KEY) return
  if (!event.newValue) {
    auth.logout()
    if (router.currentRoute.value.name !== 'login') {
      router.push({ name: 'login' })
    }
    return
  }
  if (event.newValue === auth.accessToken) return
  auth.hydrateFromStorage()
  auth.fetchMe().catch(() => {
    /* interceptor handles auth failure */
  })
})

app.mount('#app')
