import { createApp } from 'vue'
import ElementPlus from 'element-plus'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'

import 'element-plus/dist/index.css'

import App from './App.vue'
import { router } from './router'
import { pinia } from './stores'
import './styles/main.scss'

const app = createApp(App)

Object.entries(ElementPlusIconsVue).forEach(([key, component]) => {
  app.component(key, component)
})

app.use(ElementPlus)
app.use(pinia)
app.use(router)
app.mount('#app')
