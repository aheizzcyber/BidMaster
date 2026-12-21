<script setup lang="ts">
import {onMounted,ref} from 'vue'
import {useRouter,useRoute} from 'vue-router'
import UploadPdf from './UploadPdf.vue'
import {api,auth,stage} from './api'
const reviews=useRoute().path==='/reviews',pending=ref(true)
const router=useRouter()
const jobs=ref<any[]>([])
function uploaded(data:any){router.push('/project/'+data.project_id)}
onMounted(async()=>{try{jobs.value=(await api.get('/projects')).data}catch{}})
</script>
<template><article>
<div class="row"><h1>{{reviews?'审核中心':'投标项目'}}</h1><el-switch v-if="reviews" v-model="pending" active-text="待审核" inactive-text="所有记录"/>
<div v-if="auth().user?.role!=='reviewer'"><UploadPdf @uploaded="uploaded"/></div></div>
<section><el-table :data="reviews&&pending?jobs.filter(j=>j.stage.startsWith('WAITING')):jobs"  empty-text="暂无项目，上传一份招标文件开始分析">
<el-table-column label="项目文件" min-width="200"><template #default="{row}"><router-link :to="'/project/'+row.project_id">{{row.filename}}</router-link></template></el-table-column>
<el-table-column label="创建时间" min-width="170"><template #default="{row}">{{new Date(row.created).toLocaleString()}}</template></el-table-column>
<el-table-column label="阶段" width="135"><template #default="{row}"><el-tag>{{stage[row.stage]}}</el-tag></template></el-table-column>
<el-table-column prop="advice" label="投标建议" width="135"/>
</el-table></section></article></template>
