<script setup lang="ts">
import {defineAsyncComponent} from 'vue'
const PdfPreview=defineAsyncComponent(()=>import('./PdfPreview.vue'))
import {ref,onMounted,watch} from 'vue'
import {api,auth,materialCategories} from './api'
const props=defineProps<{job:any}>()
const files=ref<any[]>([]),busy=ref(false)
async function load(){
 files.value=(await api.get('/materials',{params:{scope:props.job.project_id}})).data.filter((m:any)=>m.scope===props.job.project_id)
}
async function confirm(file:any){
 busy.value=true
 try{
  await api.post('/materials/'+file.key+(file.category==='history'?'/reference-review':'/confirm'),null,{params:{scope:props.job.project_id,category:file.category==='history'?undefined:file.category}})
  await load()
 }catch{}finally{busy.value=false}
}
async function classify(file:any){
 busy.value=true
 try{await api.post('/materials/'+file.key+'/classify',null,{params:{scope:props.job.project_id}});await load()}
 catch{}finally{busy.value=false}
}
const pdfKey=ref(''),pdfOpen=ref(false)
async function original(file:any){pdfKey.value=file.key;pdfOpen.value=true}

onMounted(load)
watch(()=>props.job.version,load)
</script>
<template><section v-if="files.length"><h2>当前项目企业资料</h2>
<p>资料核验后用于后续匹配。历史响应仅供参考，无法替代企业证明。</p>
<div v-for="file in files" :key="file.key">
<strong>{{file.title}}</strong> · {{file.category==='history'?'历史参考':file.verified?'已核验':'待核验'}}
<el-button v-if="!file.verified&&file.category!=='history'&&auth().user?.role==='reviewer'" :loading="busy" @click="classify(file)">本地AI建议分类</el-button>
<el-select v-if="!file.verified&&file.category!=='history'&&auth().user?.role==='reviewer'" v-model="file.category" aria-label="资料分类" style="width:180px"><el-option v-for="(label,key) in materialCategories" :key="key" :value="key" :label="label" :disabled="key==='history'"/></el-select>
<el-button link @click="original(file)">查看原始PDF</el-button>
<el-button v-if="auth().user?.role==='reviewer'&&(!file.verified||file.facts.review_pending)" :loading="busy" @click="confirm(file)">{{file.category==='history'?'确认仅作参考':'核验资料并入库'}}</el-button>
</div><el-dialog v-model="pdfOpen" title="PDF 原文阅读" class="pdf-dialog" align-center width="min(1000px,96vw)" destroy-on-close append-to-body>
<PdfPreview v-if="pdfOpen" :url="'/materials/'+pdfKey+'/file?scope='+props.job.project_id"/>
</el-dialog></section></template>
