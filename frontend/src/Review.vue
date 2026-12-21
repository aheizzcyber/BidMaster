<script setup lang="ts">
import {computed,ref,watch} from 'vue'
import {api,auth} from './api'
import MarkdownIt from 'markdown-it'
const props=defineProps<{job:any}>(),emit=defineEmits(['reload'])
const reason=ref(''),busy=ref(false),target=ref(''),proofs=ref<any[]>([]),section=ref('项目理解')
const md=new MarkdownIt({html:false})
const d=computed(()=>props.job.payload),path=computed(()=>'/projects/'+props.job.project_id)
const editing=ref(false),draft=ref('')
const edits=ref<Record<string,string>>({})
watch(section,(next,prev)=>{
 if(editing.value){
  edits.value[prev]=draft.value
  draft.value=edits.value[next]??d.value.chapters[next].plan
 }
})
watch(()=>props.job.version,()=>{editing.value=false;edits.value={}})
const reviewer=computed(()=>auth().user?.role==='reviewer')
const risk=computed(()=>props.job.stage==='WAITING_RISK_REVIEW')
const final=computed(()=>props.job.stage==='WAITING_FINAL_REVIEW')
const blocked=computed(()=>d.value.matches.some((m:any)=>['CRITICAL','HIGH'].includes(m.level)))
const options:Record<string,string>={proposal:'技术响应方案',matrix:'偏离表',risk:'风险报告',decision:'决策建议',log:'分析记录'}
const choices=computed(()=>risk.value?['risk']:props.job.stage==='CANCELLED'?['risk','decision']:Object.keys(options))
const selected=ref<string[]>([])
const mats=computed(()=>'/materials?scope='+props.job.project_id)
async function load(){proofs.value=(await api.get(mats.value)).data.filter((m:any)=>m.scope===props.job.project_id)}
watch(()=>props.job.version,()=>{
 selected.value=choices.value.slice()
 target.value ||= d.value.matches.find((m:any)=>m.level==='HIGH'||['CRITICAL','HIGH'].includes(m.level))?.requirement_id
 if(risk.value)load().catch(()=>{})
},{immediate:true})
async function act(action:string){
 busy.value=true
 try{await api.post(path.value+'/review',{version:props.job.version,reason:reason.value,action,
 edits:action==='edit'?Object.fromEntries(Object.entries(edits.value).filter(([k,v])=>k!==section.value&&v!==d.value.chapters[k].plan)):undefined,
 body:action==='edit'?draft.value:undefined,target:['edit','return'].includes(action)?section.value:action==='rematch'?target.value:undefined})
 editing.value=false;reason.value='';emit('reload')}catch{}finally{busy.value=false}
}
async function proof(event:Event){
 const el=event.target as HTMLInputElement
 if(!el.files?.length)return
 const form=new FormData();form.append('file',el.files[0]);busy.value=true
 try{await api.post(mats.value,form);await load()}catch{}finally{busy.value=false;el.value=''}
}
async function reviewReference(key:string){
 await api.post('/materials/'+key+'/reference-review?scope='+props.job.project_id)
 await load()
}
async function confirmKey(key:string){
 busy.value=true
 try{await api.post('/materials/'+key+'/confirm?scope='+props.job.project_id);await load()}catch{}finally{busy.value=false}
}
async function download(formal:boolean){
 busy.value=true
 try{
 const resp=await api.get(path.value+'/export',{params:{version:props.job.version,formal,kinds:selected.value.join(',')},responseType:'blob'})
 const a=document.createElement('a')
 a.href=URL.createObjectURL(resp.data);a.download=decodeURIComponent(resp.headers['content-disposition'].split("''")[1]);a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),3000)
 }catch{}finally{busy.value=false}
}
</script>
<template>
<section v-if="d.pending_risks?.length">
<el-alert title="有未解决的解析风险，当前成果仅供内部分析，禁止正式审批和导出" type="warning" :closable="false"/>
<p v-for="(p,i) in d.pending_risks" :key="i">第{{p.page}}页 · {{p.reason}}</p>
<el-button v-if="auth().user?.role==='reviewer'&&job.stage==='WAITING_FINAL_REVIEW'" @click="act('reopen_parse')" :disabled="busy||job.active||!reason.trim()">返回解析复核</el-button>
</section>
<section v-if="risk||final||d.chapters||job.stage==='CANCELLED'">
<h2>{{risk?'投标决策与风险复核':d.chapters?'技术响应方案':'投标决策'}}</h2>
<el-alert v-if="blocked" type="error" title="存在未解决的关键风险。继续仅限内部评估，禁止正式审批及导出。" :closable="false"/>
<template v-if="risk">
<p>提交补充证明，由技术审核人核验后重新匹配目标条款。</p>
<label>补充 PDF <input type="file" accept=".pdf" @change="proof" :disabled="busy"></label>
<div v-for="m in proofs" :key="m.key"><strong>{{m.title}}</strong><blockquote>{{m.content}}</blockquote>
<el-button v-if="m.category==='history'&&reviewer&&m.facts.review_pending" @click="reviewReference(m.key)">核对冲突并仅保留参考</el-button>
<el-button v-if="m.category!=='history'&&reviewer&&!m.indexed" @click="confirmKey(m.key)" :loading="busy">确认并入库</el-button><small>{{m.category==='history'?'仅参考 · '+(m.facts.conflicts||[]).join('、'):m.indexed?'已核验':'待核验'}}</small></div>
<el-select v-model="target" aria-label="复算条款" style="margin-top:12px"><el-option v-for="r in d.requirements" :key="r.requirement_id" :value="r.requirement_id" :label="r.requirement_id+' · '+r.title"/></el-select>
</template>
<template v-if="d.chapters">
<el-select v-model="section" aria-label="技术方案章节"><el-option v-for="k in ['项目理解','总体技术方案','关键技术响应','项目实施方案','服务保障方案','企业能力与案例']" :key="k" :value="k"/></el-select>
<template v-if="editing"><small>可切换章节继续修订。提交时一并保存并重新审查全部章节。</small>
<el-input type="textarea" :rows="8" aria-label="修订章节" v-model="draft"/></template>
<div v-else v-html="md.render(d.chapters[section].plan)"></div>
<details v-if="d.chapters[section].facts?.length"><summary>本章条款与核验依据</summary>
<p v-for="fact in d.chapters[section].facts" :key="fact">{{fact}}</p></details>
<small>关联证据 · {{d.chapters[section].refs.join('、')||'暂无引用'}}</small>
<el-alert v-for="(issues,k) in d.issues" :key="k" type="warning" :title="String(k)+' · '+issues.join('，')"/>
</template>
<template v-if="risk||final">
<p v-if="!reviewer">由指定技术审核人李华审批</p>
<el-input v-model="reason" aria-label="审核理由" placeholder="填写审核或变更理由" style="margin:12px 0"/>
<el-button v-if="final&&auth().user?.role!=='admin'&&!editing" @click="editing=true;draft=d.chapters[section].plan">编辑章节</el-button>
<el-button v-if="editing" @click="act('edit')" :disabled="!reason.trim()||!draft.trim()||busy||job.active">提交修订并重审</el-button>
<el-button-group v-if="!editing" :disabled="busy||job.active||!reason.trim()">
<el-button v-if="risk" @click="act('rematch')" :disabled="busy||job.active||!reason.trim()">重新匹配</el-button>
<el-button v-if="risk&&reviewer" type="primary" @click="act('accept')" :disabled="busy||job.active||!reason.trim()">{{blocked?'接受风险并仅作内部分析':'确认继续投标'}}</el-button>
<el-button v-if="risk&&reviewer" type="danger" plain @click="act('cancel')" :disabled="busy||job.active||!reason.trim()">放弃投标</el-button>
<el-button v-if="final&&reviewer" @click="act('return')" :disabled="busy||job.active||!reason.trim()">退回重写</el-button>
<el-button v-if="final&&reviewer&&!d.document.partial" type="primary" :disabled="blocked||!!d.pending_risks?.length||!!Object.keys(d.issues||{}).length||busy||job.active||!reason.trim()" @click="act('approve')">最终确认</el-button>
</el-button-group>
</template>
<p v-for="h in d.history" :key="h.time">{{h.actor}} · V{{h.version}} · <span>{{h.reason}}</span></p>
<el-divider/>
<el-checkbox-group v-model="selected"><el-checkbox v-for="k in choices" :key="k" :value="k">{{options[k]}}</el-checkbox></el-checkbox-group>
<el-button @click="download(false)" :disabled="busy||job.active||!selected.length">下载内部版</el-button>
<el-button type="primary" @click="download(true)" :disabled="busy||job.active||!selected.length||d.document.partial||job.stage!=='COMPLETED'||blocked">正式导出</el-button>
<small v-if="job.stage!=='COMPLETED'"> 需通过最终审核</small>
</section></template>
