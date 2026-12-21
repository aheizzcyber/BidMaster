<script setup lang="ts">
import {onMounted,ref,computed,onUnmounted} from 'vue'
import {defineAsyncComponent} from 'vue'
const PdfPreview=defineAsyncComponent(()=>import('./PdfPreview.vue'))
import UploadPdf from './UploadPdf.vue'
import {api,auth,stream,materialCategories} from './api'
const docs=ref<any[]>([]),q=ref(''),category=ref(''),question=ref(''),msg=ref(''),sources=ref<any[]>([]),busy=ref(false),detail=ref<any>(),open=ref(false)
const controller=new AbortController()
const labels=materialCategories
const list=computed(()=>docs.value.filter(d=>(!category.value||category.value===d.category)&&[d.key,d.title,d.content].join(' ').toLowerCase().includes(q.value.toLowerCase())))
async function refresh(){docs.value=(await api.get('/materials')).data}
async function change(path:string,body?:FormData){
 busy.value=true
 try{await api.post(path,body);await refresh()}catch{}finally{busy.value=false}
}
async function ask(){
 busy.value=true;sources.value=[];msg.value='正在检索企业材料…'
 try{
 await stream('/ask?question='+encodeURIComponent(question.value),controller.signal,e=>{
 msg.value=e.answer||({RETRIEVING:'检索中…',VERIFYING:'核对原文…',FAILED:'问答失败，请稍后重试'} as Record<string,string>)[e.stage]
 sources.value=e.sources||[]
 })
 }catch{msg.value='连接已断开，请重新查询'}finally{busy.value=false}
}
const pdfOpen=ref(false),pdfKey=ref(''),pdfPage=ref(1)
async function file(key:string,page=1){pdfKey.value=key;pdfPage.value=page;pdfOpen.value=true}

onMounted(()=>refresh().catch(()=>{}));onUnmounted(()=>controller.abort())
</script>
<template><article><h1>企业知识库</h1>
<section><h2>向企业资料提问</h2>
<form class="row" @submit.prevent="ask"><el-input style="flex:1" aria-label="企业问题" v-model="question" placeholder="我们有哪些政务项目案例？"/>
<el-button native-type="submit" type="primary" :loading="busy" :disabled="!question.trim()">检索问答</el-button></form>
<blockquote v-if="msg" aria-live="polite">{{msg}}</blockquote>
<el-button v-for="s in sources" :key="s.key+s.page" link type="primary" @click="file(s.key)">{{s.key}} · {{s.title}} 第 {{s.page}} 页</el-button>
</section>
<section><div class="row"><h2>企业资料 · {{list.length}}</h2>
<el-input v-model="q" placeholder="搜索资料" aria-label="搜索资料" clearable style="width:190px"/>
<el-select v-model="category" clearable placeholder="全部分类" aria-label="资料分类" style="width:160px"><el-option v-for="(v,k) in labels" :key="k" :value="k" :label="v"/></el-select>
</div>
<p v-if="auth().user?.role==='admin'"><UploadPdf material @uploaded="refresh"/><el-button @click="change('/reindex')" :loading="busy">重新向量化</el-button></p>
<el-table :data="list" empty-text="没有符合条件的资料"><el-table-column label="资料" min-width="210"><template #default="{row}"><small>{{labels[row.category]}} · {{row.key}}</small><br>{{row.title}}<p v-if="row.facts.review_pending">待人工核对 {{row.facts.conflicts?.length?'· 等级冲突 '+row.facts.conflicts.join('、'):''}}</p></template></el-table-column>
<el-table-column label="状态" width="110"><template #default="{row}">{{row.category==='history'?'仅参考':row.indexed?'已向量化':row.verified?'待索引':'待核验'}}</template></el-table-column>
<el-table-column label="操作" min-width="180"><template #default="{row}"><el-button link type="primary" @click="detail=row;open=true">分块详情</el-button><el-button link @click="file(row.key)">原文</el-button>
<el-button v-if="row.facts.review_pending&&auth().user?.role==='reviewer'" @click="change('/materials/'+row.key+'/reference-review')">复核并保留参考</el-button>
<el-button v-if="!row.verified&&row.category!=='history'&&auth().user?.role==='admin'" :loading="busy" @click="change('/materials/'+row.key+'/classify')">本地AI建议分类</el-button>
<el-select v-if="!row.verified&&row.category!=='history'&&auth().user?.role==='admin'" v-model="row.category" aria-label="核验资料分类" style="width:180px"><el-option v-for="(label,key) in labels" :key="key" :value="key" :label="label" :disabled="key==='history'"/></el-select>
<el-button v-if="row.category!=='history'&&!row.indexed&&auth().user?.role==='admin'" :loading="busy" @click="change('/materials/'+row.key+'/confirm?category='+row.category)">核验入库</el-button></template></el-table-column></el-table></section>
<el-drawer v-model="open" :title="detail?.title" size="min(540px,96vw)">
  <small>字符数包含空格和换行。为保留上下文，相邻段落可能有重复内容。</small>
  <div v-for="c in detail?.chunks" :key="c.page+'-'+c.offset">
    第 {{c.page}} 页 · 本段共 {{Array.from(c.text).length}} 个字符
    <el-button link @click="file(detail.key,c.page)">定位原始PDF</el-button><blockquote>{{c.text}}</blockquote>
  </div>
</el-drawer>
<el-dialog v-model="pdfOpen" title="PDF 原文阅读" class="pdf-dialog" align-center width="min(1000px,96vw)" destroy-on-close append-to-body><PdfPreview v-if="pdfOpen" :key="pdfKey+'-'+pdfPage" :url="'/materials/'+pdfKey+'/file'" :initial-page="pdfPage"/></el-dialog>
</article></template>
