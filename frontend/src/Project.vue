<script setup lang="ts">
import {defineAsyncComponent} from 'vue'
const PdfPreview=defineAsyncComponent(()=>import('./PdfPreview.vue'))
import AgentFlow from "./AgentFlow.vue"
import Weights from "./Weights.vue"
import ProjectMaterials from "./ProjectMaterials.vue"
import {ref,computed,onMounted,onUnmounted} from 'vue'
import Review from './Review.vue'
import ParseReview from './ParseReview.vue'
import {useRoute} from 'vue-router'
import {api,stage,risk,stream} from './api'
const rawOpen=ref(false),rawPage=ref(1)
function original(page=1){rawPage.value=page;rawOpen.value=true}
const versions=ref<any[]>([]),history=ref(false)
async function loadVersions(){try{versions.value=(await api.get(path+'/versions')).data;history.value=true}catch{}}
const path='/projects/'+useRoute().params.id
const job=ref<any>(),events=ref<any[]>([]),selected=ref<any>(),drawer=ref(false),filter=ref(''),offline=ref(false)
const tokenSummary=computed(()=>{
 const calls=events.value.filter((e:any)=>e.node==='模型任务')
 return {input:calls.reduce((n:number,e:any)=>n+(e.input_tokens??0),0),
  output:calls.reduce((n:number,e:any)=>n+(e.output_tokens??0),0),
  cost:calls.reduce((n:number,e:any)=>n+(e.estimated_cost_micro??0),0),
  missing:calls.filter((e:any)=>e.input_tokens==null||e.output_tokens==null).length}
})
const data=computed(()=>job.value?.payload)
const rows=computed(()=>(data.value?.requirements||[]).map((r:any,i:number)=>({...r,...data.value.matches?.[i]})).filter((r:any)=>!filter.value||r.status===filter.value))
let controller=new AbortController()
let refreshIssued=0,refreshApplied=0
async function refresh(){
 const sequence=++refreshIssued
 const incoming=(await api.get(path)).data
 // 迟到的旧请求不得覆盖较新的工作流快照。
 if(!job.value||incoming.version>job.value.version||(incoming.version===job.value.version&&sequence>=refreshApplied)){
  refreshApplied=sequence;job.value=incoming
 }
}
async function connect(){
 controller.abort();controller=new AbortController();const signal=controller.signal
 while(!signal.aborted){
  try{
   await refresh()
   await stream(path+'/events?after='+(events.value[0]?.seq||0),signal,e=>{
    offline.value=false
    if(events.value.some((existing:any)=>existing.seq===e.seq))return
    events.value.unshift(e)
    events.value.sort((a:any,b:any)=>b.seq-a.seq)
    if(e.version)void refresh()
   })
   await refresh();offline.value=false
   if(!job.value.active)return
  }catch{if(signal.aborted)return;offline.value=true}
  await new Promise(r=>setTimeout(r,1500))
 }
}
async function resume(){try{await api.post(path+'/resume');await connect()}catch{}}
onMounted(connect);onUnmounted(()=>controller.abort())
</script>
<template><article>
<router-link to="/">← 投标项目</router-link>
<el-alert v-if="offline" title="连接中断，正在恢复进度" type="warning"/>
<template v-if="job">
<div class="row"><h1>{{job.filename}}</h1><el-button @click="loadVersions">历史版本</el-button>
<el-drawer v-model="history" title="历史版本" size="min(600px,95vw)"><el-collapse><el-collapse-item v-for="v in versions" :key="v.version" :title="'V'+v.version+' · '+stage[v.stage]"><p>{{v.payload.updated}}</p><p v-for="m in v.payload.matches" :key="m.requirement_id">{{m.requirement_id}} · {{m.status}} · {{m.reason}}</p><blockquote v-for="(c,k) in v.payload.chapters" :key="k">{{k}} · {{c.plan}}</blockquote></el-collapse-item></el-collapse></el-drawer><el-tag data-testid="project-status" :data-active="String(job.active)">{{stage[job.stage]}}</el-tag></div>
<p v-if="events.some((e:any)=>e.node==='模型任务')">
模型任务记录 · 本地 {{events.filter((e:any)=>e.node==='模型任务'&&e.provider==='ollama').length}} 次 · 云端 {{events.filter((e:any)=>e.node==='模型任务'&&e.provider==='deepseek').length}} 次
<small>含校验失败的尝试，明细可在执行动态中查看。</small>
<br>已收到用量回执 · 输入 {{tokenSummary.input}} Token · 输出 {{tokenSummary.output}} Token · 估计费用 {{(tokenSummary.cost/1e6).toFixed(4)}} 元
<span v-if="tokenSummary.missing">（{{tokenSummary.missing}} 个任务未回传用量，以上不含未知消耗）</span></p>
<el-button v-if="data.source_pdf" @click="original()">查看招标PDF原文</el-button>
<p>版本 V{{job.version}} · {{data.advice||'等待分析结果'}} · 项目 {{job.project_id.slice(0,8)}}</p>
<el-button v-if="!job.active&&!['CANCELLED','COMPLETED'].includes(job.stage)&&!job.stage.startsWith('WAITING')" @click="resume">恢复执行 {{data.error}}</el-button>
<el-alert v-if="data.error" :title="data.error" type="error" :closable="false"/>
<el-alert v-if="data.document.partial" title="仅分析所选页，无法判定整份文件，禁止正式导出" type="warning" :closable="false"/>
<AgentFlow :key="job.project_id" :job="job"/><div id="parse-review"><ParseReview v-if="job.stage==='WAITING_PARSE_REVIEW'" :key="job.version" :job="job" @reload="connect"/></div>
<div class="split"><section>
<div class="row"><h2>需求响应矩阵 · {{rows.length}}</h2>
<el-select aria-label="匹配状态" v-model="filter" clearable placeholder="全部状态" style="width:140px">
<el-option v-for="s in ['完全满足','部分满足','不满足','证据不足','证据冲突']" :key="s" :value="s"/></el-select></div>
<el-table :data="rows" empty-text="当前无匹配条款">
<el-table-column label="招标要求" min-width="185"><template #default="{row}"><small>{{row.requirement_id}} · 第 {{row.page}} 页</small><br>{{row.quote}}</template></el-table-column>
<el-table-column label="匹配与风险" width="125"><template #default="{row}"><el-tag :type="row.status==='完全满足'?'success':['HIGH','CRITICAL'].includes(row.level)?'danger':'warning'">{{row.status||'匹配中'}}</el-tag><br>{{row.level?risk[row.level]+"风险":"待核验"}}</template></el-table-column>
<el-table-column label="证据" width="115"><template #default="{row}">{{row.evidence?.[0]?.key||'—'}}<br><el-button link type="primary" @click="selected=row;drawer=true">查看证据</el-button></template></el-table-column>
</el-table></section>
<section class="feed"><h2>执行动态</h2><div v-for="e in events" :key="e.seq"><small>{{new Date(e.time).toLocaleTimeString()}} · {{stage[e.stage]}}</small><br><span>{{e.node||stage[e.stage]}}</span> {{e.requirement}} {{e.reason||e.error}} {{e.page?"第 "+e.page+" 页":""}} {{e.count!=null?e.count:''}}{{e.total?'/'+e.total:''}}</div></section></div>
<section v-if="data.scores">
<h2>企业能力匹配</h2>
<p>已证实匹配度 {{data.scores.confirmed}}% · 潜在匹配度上限 {{data.scores.upper}}% · 证据覆盖率 {{data.scores.coverage.toFixed(1)}}%</p>
<p>{{data.scores.advice}} · {{data.scores.disclaimer}}</p>
<small>{{data.scores.basis}}</small>
</section>
<Weights :key="job.version" :job="job" @reload="connect"/>
<ProjectMaterials :job="job"/>
<div id="decision-review"><Review v-if="data.matches" :job="job" @reload="connect"/></div><el-drawer v-model="drawer" title="条款证据与判断" size="min(880px,96vw)">
<template v-if="selected"><h2>{{selected.requirement_id}} · {{selected.title}}</h2>
<el-tag :type="selected.mandatory?'warning':'info'">{{selected.mandatory?'强制要求':'非强制要求'}}</el-tag>
 <el-tag v-if="selected.level" :type="selected.level==='LOW'?'success':'danger'">{{risk[selected.level]}}风险 · {{selected.status}}</el-tag>
<div class="comparison"><div><h3>招标原文</h3>
<small>{{job.filename}} · 第 {{selected.page}} 页</small><blockquote>{{selected.quote}}</blockquote>
<p v-if="selected.consequence">{{selected.consequence}}</p><template v-if="selected.disqualifying"><h3>否决依据 · 第 {{selected.veto_page||selected.page}} 页</h3>
<blockquote>{{selected.veto_quote}}</blockquote></template></div><div>
<h3>企业证据</h3><p v-if="!selected.evidence?.length">尚无有效证据，请补充证明并重新匹配。</p>
<div v-for="e in selected.evidence" :key="e.key"><small>{{e.key}} · {{e.title}} · 第 {{e.page}} 页</small><blockquote>{{e.text}}</blockquote></div>
</div></div>
<el-button v-if="data.source_pdf" @click="original(selected.page)">定位PDF原页</el-button>
<el-button v-if="data.source_pdf&&selected.veto_page" @click="original(selected.veto_page)">定位否决依据页</el-button>
<h3>判断依据</h3>{{selected.reason}}
<p v-if="selected.level==='CRITICAL'">建议停止正式投标。接受风险仅可继续内部评估。</p>
<p v-else-if="selected.level==='HIGH'">建议核验缺口，补交材料后重新匹配本条款。</p>
<p v-else-if="selected.level==='MEDIUM'">请在响应方案中保留偏离说明。</p>
<p v-for="h in data.history" :key="h.time">{{h.actor}} · {{h.reason}}</p>
</template></el-drawer>
<el-dialog v-model="rawOpen" title="招标PDF原文" class="pdf-dialog" align-center width="min(1000px,96vw)" destroy-on-close append-to-body>
<PdfPreview v-if="rawOpen" :key="rawPage" :url="path+'/file'" :initial-page="rawPage"/>
</el-dialog>
</template></article></template>
<style scoped>
.comparison{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px;overflow-wrap:anywhere}
@media(max-width:720px){.comparison{grid-template-columns:1fr;gap:0}}
</style>


