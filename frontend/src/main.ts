import {createApp} from 'vue'
import {createPinia} from 'pinia'
import {createRouter,createWebHashHistory} from 'vue-router'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'
import './style.css'
import App from './App.vue'
import List from './List.vue'
const router=createRouter({history:createWebHashHistory(),routes:[
 {path:'/company',component:()=>import('./Company.vue')},{path:'/dashboard',component:()=>import('./Home.vue')},{path:'/library',component:()=>import('./Knowledge.vue')},{path:'/reviews',component:List},{path:'/',component:List},{path:'/project/:id',component:()=>import('./Project.vue')}
]})
createApp(App).use(createPinia()).use(router).use(ElementPlus,{locale:zhCn}).mount('#app')
