<script setup lang="ts">
import {ref,onMounted,onUnmounted} from 'vue'
import {useRouter} from 'vue-router'
import {DataAnalysis,Collection,Checked,FolderOpened,SwitchButton,Right} from '@element-plus/icons-vue'
import {auth,api} from './api'
const store=auth(),router=useRouter(),loading=ref(false)
const company=ref('企业智能投标助手')
async function refreshCompany(){if(store.user)company.value=(await api.get('/company')).data.name}
window.addEventListener('company-updated',refreshCompany)
onUnmounted(()=>window.removeEventListener('company-updated',refreshCompany))
const runtime=ref<any>(),username=ref(''),password=ref('')
const environmentLabel=()=>({demo:'演示环境 · 虚拟企业资料',test:'测试环境 · 虚拟企业资料',production:'正式环境'} as Record<string,string>)[runtime.value?.environment]||'正在检查环境'
const users=[['engineer','张明','售前工程师'],['reviewer','李华','技术审核人'],['admin','王伟','系统管理员']]
async function login(username:string){
 loading.value=true
 try{
 const {data}=await api.post('/login',{username,demo:!!runtime.value?.demo_login,password:runtime.value?.demo_login?undefined:password.value})
 sessionStorage.setItem('token',data.token)
 store.token=data.token;store.user=data.user;password.value='';await refreshCompany()
 }catch{}finally{loading.value=false}
}
onMounted(async()=>{runtime.value=(await api.get('/runtime')).data;if(store.token)try{{store.user=(await api.get('/me')).data;await refreshCompany()}}catch{store.logout()}})
</script>
<template>
<div v-if="!store.user" class="login">
<section><strong class="brand"><b>B</b> BidMaster</strong><h1>智能投标工作台</h1>
<p>{{environmentLabel()}}</p>
<el-form v-if="runtime&&!runtime.demo_login" @submit.prevent="login(username)">
<el-input v-model="username" aria-label="用户名" placeholder="用户名"/>
<el-input v-model="password" type="password" show-password aria-label="密码" placeholder="密码"/>
<el-button native-type="submit" :loading="loading" :disabled="!username||!password">登录</el-button>
</el-form>
<template v-if="runtime?.demo_login"><button v-for="[id,name,role] in users" class="person" :key="id" :disabled="loading" @click="login(id)"><strong>{{name}}</strong>{{role}}<el-icon><Right/></el-icon></button></template>
</section></div>
<div v-else class="shell">
<aside><strong class="brand"><b>B</b> BidMaster</strong>
<router-link to="/dashboard"><el-icon><DataAnalysis/></el-icon>工作台</router-link><router-link to="/"><el-icon><FolderOpened/></el-icon>投标项目</router-link>
<router-link to="/library"><el-icon><Collection/></el-icon>企业知识库</router-link><router-link to="/reviews"><el-icon><Checked/></el-icon>审核中心</router-link><router-link to="/company">企业设置</router-link></aside>
<main><header><span>{{company}} · {{environmentLabel()}}</span><el-button text :icon="SwitchButton" @click="store.logout();router.push('/')">{{store.user.name}} · 切换账号</el-button></header>
<router-view :key="$route.fullPath"/></main>
</div></template>
