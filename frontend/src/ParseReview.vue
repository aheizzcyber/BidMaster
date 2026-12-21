<script setup lang="ts">
import {defineAsyncComponent} from 'vue'
const PdfPreview=defineAsyncComponent(()=>import('./PdfPreview.vue'))
import {computed,ref,watch} from 'vue'
import {auth,api} from './api'
const props=defineProps<{job:any}>()
const emit=defineEmits(['reload'])
const pdfOpen=ref(false),pdfPage=ref(1)
const data=props.job.payload
const index=ref<number>(data.problems[0]?.batch??0)
const position=ref(0),reason=ref('对照原文核验条款及适用范围'),busy=ref(false)
const deadline=ref(data.proposed_deadline||'')
const batch=ref<any>()
const item=computed(()=>batch.value.items[position.value])
const natureOverride=ref("")
watch([index,position],()=>{natureOverride.value=""})
const nature=computed({
 get:()=>natureOverride.value||(item.value?.review_pending?'pending':item.value?.category==='否决性条款'?'veto':item.value?.veto_quote?'pending':item.value?.mandatory?'mandatory':'general'),
 set:(value:string)=>{
  natureOverride.value=value
  if(!item.value)return
  item.value.review_pending=value==='pending'
  if(value==='pending')return
  if(value==='veto'){item.value.category='否决性条款';item.value.mandatory=true;return}
  item.value.veto_quote='';item.value.veto_page=null
  item.value.mandatory=value==='mandatory'
  if(item.value.category==='否决性条款')item.value.category='技术要求'
 }
})
const role=auth().user?.role
const canEdit=role==='engineer'||role==='reviewer'
const pages=computed(()=>data.document.pages.filter((p:any)=>data.batch_pages[index.value].includes(p.number)))
watch(index,()=>{
 batch.value=JSON.parse(JSON.stringify(data.batches[index.value]))
 position.value=data.problems.find((p:any)=>p.batch===index.value)?.item??0
},{immediate:true,flush:'sync'})
function selectIssue(issue:any){
 if(issue.batch!=null){
  index.value=issue.batch
  position.value=issue.item??0
 }
}
function add(){
 position.value=batch.value.items.length
 batch.value.items.push({page:pages.value[0].number,title:'',quote:'',mandatory:false,category:'技术要求',veto_quote:''})
}
async function submit(action:string){
 busy.value=true
 const save=action==='correct_parse'||action==='confirm_parse'
 try{
  await api.post('/projects/'+props.job.project_id+'/review',{
   action,version:props.job.version,reason:reason.value,batch:index.value,
   correction:save?batch.value:undefined,deadline:save&&deadline.value?deadline.value:undefined
  })
  emit('reload')
 }catch{}finally{busy.value=false}
}
</script>
<template><section>
<el-alert v-if="data.diagnostics?.length" :title="'已排除 '+data.diagnostics.length+' 条模型误引处理指令的输出，原始版本仍保留。'" type="warning" :closable="false"/>
<h2>解析复核 · {{data.problems.length}} 项待处理</h2>
<p>已保留 {{data.batches.length}} 批。每次保存当前批次，全部核实后由技术审核人放行。</p>
<div class="issues"><div v-for="(p,i) in data.problems" :key="i">
<el-button link type="primary" @click="selectIssue(p)">{{p.page?'第 '+p.page+' 页 · ':''}}{{p.reason}}</el-button> {{p.excerpt}}
</div></div>
<details open><summary>采购时间</summary>
<p v-for="(t,i) in data.times" :key="i">第 {{t.page}} 页 · {{t.quote}} {{t.submission?'（提交截止）':''}}</p>
<label>提交截止日期 <input type="date" v-model="deadline" :disabled="!canEdit"></label></details>
<div class="row">
<el-select v-model="index" aria-label="解析批次"><el-option v-for="(nums,i) in data.batch_pages" :key="i" :value="i" :label="'批次 '+(Number(i)+1)+' · 第 '+nums.join('、')+' 页'"/></el-select>
<el-select v-model="position" aria-label="修正条款"><el-option v-for="(r,i) in batch.items" :key="i" :value="i" :label="r.title"/></el-select>
</div>
<div class="compare"><div class="original"><article v-for="p in pages" :key="p.number"><strong>第 {{p.number}} 页</strong><el-button v-if="data.source_pdf" link @click="pdfPage=p.number;pdfOpen=true">查看原始PDF此页</el-button><p>{{p.text}}</p></article></div>
<div>
<el-form v-if="item" :disabled="!canEdit" label-position="top">
<el-form-item label="请确认条款性质">
<el-radio-group v-model="nature">
<el-radio value="veto">明确否决条款</el-radio>
<el-radio value="mandatory">普通强制要求</el-radio>
<el-radio value="general">一般性要求</el-radio>
<el-radio value="pending">暂时无法判断</el-radio>
</el-radio-group>
<small>明确否决仍须提供原文依据。无法判断时由审核人保留风险继续。</small>
</el-form-item>
<el-form-item label="条款标题"><el-input v-model="item.title"/></el-form-item>
<el-form-item label="原文页码"><el-input-number v-model="item.page" :min="1"/></el-form-item>
<el-form-item label="招标原文"><el-input type="textarea" :rows="4" v-model="item.quote"/></el-form-item>
<el-select v-model="item.category" aria-label="条款类别"><el-option v-for="name in ['项目基本信息','资格要求','技术要求','商务要求','评分标准','否决性条款']" :key="name" :value="name" :label="name"/></el-select>
<el-checkbox v-model="item.mandatory">强制要求</el-checkbox>
<el-form-item label="否决依据原文"><el-input type="textarea" v-model="item.veto_quote"/></el-form-item>
<el-form-item label="依据页码（默认原文页）"><el-input-number :model-value="item.veto_page??undefined" @change="(v:number|undefined)=>item.veto_page=v??null" :min="1"/></el-form-item>
</el-form>
<el-button v-if="canEdit" @click="add">补录遗漏条款</el-button>
</div></div>
<p v-for="h in data.history" :key="h.time">{{h.time}} · {{h.actor}} · {{h.reason}}</p>
<el-input v-model="reason" aria-label="复核理由" placeholder="填写核验依据或重试原因"/>
<el-button-group :disabled="busy||job.active||!reason.trim()">
<el-button @click="submit('revalidate')" :disabled="busy||job.active||!reason.trim()">重新校验已有结果</el-button>
<el-button @click="submit('retry_batch')" :disabled="busy||job.active||!reason.trim()">仅重提当前批次（计费）</el-button>
<el-button v-if="canEdit" @click="submit('correct_parse')" :disabled="busy||job.active||!reason.trim()">保存修正</el-button>
<el-button v-if="role==='reviewer'" @click="submit('continue_parse')" :disabled="busy||job.active||!reason.trim()">保留风险继续分析</el-button>
<el-button v-if="role==='reviewer'" type="primary" @click="submit('confirm_parse')" :disabled="busy||job.active||!reason.trim()">确认并进入匹配</el-button>
</el-button-group>
<el-dialog v-model="pdfOpen" title="招标PDF原文" class="pdf-dialog" align-center width="min(1000px,96vw)" destroy-on-close append-to-body>
<PdfPreview v-if="pdfOpen" :key="pdfPage" :url="'/projects/'+job.project_id+'/file'" :initial-page="pdfPage"/>
</el-dialog></section></template>
<style scoped>
.compare{display:grid;grid-template-columns:1fr 1fr;gap:22px;margin:16px 0}
.original,.issues{max-height:440px;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere}
.issues{max-height:170px}.row,details,.el-button-group{margin:14px 0}
@media(max-width:720px){.compare{grid-template-columns:1fr}}
</style>
