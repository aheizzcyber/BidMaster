<script setup lang="ts">
import {computed,ref} from 'vue'
import {VueFlow,Position,type Node,type Edge} from '@xyflow/vue'
import '@xyflow/vue/style.css'
const props=defineProps<{job:any}>()
const expanded=ref(false)
const review=computed(()=>props.job.stage==='WAITING_PARSE_REVIEW')
const decision=computed(()=>['WAITING_RISK_REVIEW','WAITING_FINAL_REVIEW'].includes(props.job.stage)&&props.job.payload.matches)
function jump(){
 document.getElementById(review.value?'parse-review':'decision-review')?.scrollIntoView()
}
const stages=['PARSING','MATCHING','WAITING_RISK_REVIEW','GENERATING','REVIEWING','WAITING_FINAL_REVIEW','COMPLETED']
const names=['招标解析 Agent','企业能力匹配 Agent','人工投标决策','技术方案生成 Agent','独立风险审查 Agent','最终人工审批']
const current=computed(()=>props.job.stage==='WAITING_PARSE_REVIEW'?0:stages.indexOf(props.job.stage))
const nodes=computed<Node[]>(()=>[
 ...names.map((name,i)=>{
  const active=current.value===i
  const done=props.job.stage==='COMPLETED'||current.value>i
  const state=done?'已完成':active?(props.job.stage.startsWith('WAITING')?'待人工处理':'执行中'):'等待中'
  return {id:String(i),sourcePosition:Position.Right,targetPosition:Position.Left,position:{x:i*173,y:0},data:{label:name+'\n'+state},
   style:{padding:'10px 2px',whiteSpace:'pre-line',fontSize:'14px',color:done?'#116449':active?'#15489e':'#455970',background:done?'#e8f7ef':active?'#e8f0ff':'#f5f7fa',border:active?'2px solid #2563eb':'1px solid #cad4e2',width:'145px',borderRadius:'8px'}}
 }),
 {id:'knowledge',sourcePosition:Position.Right,position:{x:0,y:88},style:{background:'#fff',color:'#25496a',border:'1px solid #abc1d8',width:'145px',borderRadius:'8px'},data:{label:props.job.payload.knowledge_materials!=null?'已核验公共资料 · '+props.job.payload.knowledge_materials+' 份':'复用已有企业知识库'}}
])
const edges=computed<Edge[]>(()=>[
 ...names.slice(1).map((_,i)=>({id:'e'+i,source:String(i),target:String(i+1),animated:current.value===i+1})),
 {id:'knowledge-match',source:'knowledge',target:'1',animated:props.job.stage==='MATCHING'}
])
</script>
<template>
<section class="analysis-progress">
 <div class="row">
  <h2>投标分析进度</h2>
  <el-button link type="primary" :aria-expanded="expanded" @click="expanded=!expanded">{{expanded?'收起':'查看'}}智能体协作详情 {{expanded?'▴':'▾'}}</el-button>
 </div>
 <el-steps simple :active="current" finish-status="success">
  <el-step v-for="t in ['条款提取','能力匹配','风险审核','方案生成','独立审查','最终审核']" :key="t" :title="t"/>
 </el-steps>
 <div v-if="review||decision" class="row next">
  <span v-if="review">已提取 {{job.payload.requirements?.length??0}} 条招标要求 · {{job.payload.problems?.length??0}} 项待确认</span>
  <span v-else>{{job.stage==='WAITING_RISK_REVIEW'?'请核对企业证明和风险，确认是否继续投标。':'请检查技术响应方案和审查结果。'}}</span>
  <el-button type="primary" @click="jump">{{review?'立即复核':'查看审核事项'}}</el-button>
 </div>
 <div v-if="expanded" class="diagram">
  <VueFlow v-if="current>=0" color-mode="light" :nodes="nodes" :edges="edges" fit-view :nodes-draggable="false" :nodes-connectable="false" :elements-selectable="false" :pan-on-drag="false" :zoom-on-scroll="false" :zoom-on-double-click="false"/>
  <p v-else>当前阶段暂无协作进度，请查看项目状态。</p>
 </div>
</section>
</template>
<style scoped>
h2{margin:0}
.el-steps{margin-top:14px;overflow:auto}
.next,.diagram{margin-top:14px;border-radius:8px;background:#f3f7fd}
.next{padding:10px 14px;color:#234b7b}
.diagram{overflow:auto;border:1px solid #dae5f3}
.diagram :deep(.vue-flow){height:198px;min-width:920px;background:#f7faff}
.diagram :deep(.vue-flow__edge-path){stroke:#7491b5;stroke-width:1.6}
.diagram :deep(.vue-flow__handle){opacity:0}
</style>

