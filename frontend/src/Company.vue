<script setup lang="ts">
import {ref,onMounted} from 'vue'
import {api,auth} from './api'
import {ElMessage} from 'element-plus'
const profile=ref<Record<string,string>>({})
const busy=ref(false)
const fields:Record<string,string>={name:'企业名称',short_name:'企业简称',industry:'所属行业',introduction:'企业简介',businesses:'主营业务',products:'产品与服务',regions:'服务区域',style:'方案撰写风格',language:'默认响应语言'}
onMounted(async()=>{profile.value=(await api.get('/company')).data})
async function save(){
 busy.value=true
 try{await api.put('/company',profile.value);ElMessage.success('企业设置已保存');window.dispatchEvent(new Event('company-updated'))}
 catch{}finally{busy.value=false}
}
</script>
<template><article><h1>企业设置</h1>
<el-alert title="企业自述仅用于背景理解。资质、业绩及履约能力仍需有效证明。" type="info" :closable="false"/>
<el-form label-position="top" style="max-width:760px;margin-top:24px" @submit.prevent="save">
<el-form-item v-for="(label,key) in fields" :key="key" :label="label" :required="key==='name'">
<el-input v-model="profile[key]" :aria-label="label" :disabled="auth().user?.role!=='admin'" :type="['introduction','businesses','products'].includes(key)?'textarea':'text'"/>
</el-form-item>
<el-button v-if="auth().user?.role==='admin'" native-type="submit" type="primary" :loading="busy" :disabled="!profile.name?.trim()">保存企业设置</el-button>
</el-form></article></template>
