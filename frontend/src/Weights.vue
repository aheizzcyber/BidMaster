<script setup lang="ts">
import {ref,computed} from 'vue'
import {api,auth} from './api'
const props=defineProps<{job:any}>(),emit=defineEmits(['reload'])
const rows=ref(Object.keys(props.job.payload.scores?.weights||{}).map(d=>{const candidates=(props.job.payload.weight_suggestions||[]).filter((r:any)=>r.dimension===d);return candidates.length===1?candidates[0]:{dimension:d,weight:0,page:1,quote:''}}))
const busy=ref(false)
const valid=computed(()=>rows.value.length>0&&rows.value.every(r=>r.weight>0&&r.quote.trim()))
async function save(){
 busy.value=true
 try{
 await api.post('/projects/'+props.job.project_id+'/review',{action:'set_weights',version:props.job.version,reason:'对照采购文件确认各适用维度权重',weights:rows.value})
 emit('reload')
 }catch{}finally{busy.value=false}
}
</script>
<template><details v-if="auth().user?.role==='reviewer'&&job.stage==='WAITING_RISK_REVIEW'">
<summary>按采购文件确认评分权重</summary>
<p>自动提取结果仅为建议，请对照原文确认。填写当前适用维度的分值或百分比及原文依据。无法映射的商务报价和主观评分不纳入能力匹配度。</p>
<div v-for="row in rows" :key="row.dimension" style="margin:16px 0">
<strong>{{row.dimension}}</strong>
<el-input-number v-model="row.weight" :min="0" :aria-label="row.dimension+'权重'"/>
<el-input-number v-model="row.page" :min="1" aria-label="评分依据页码"/>
<el-input v-model="row.quote" type="textarea" placeholder="粘贴含对应分值或百分比的评分原文" aria-label="评分原文"/>
</div><el-button :loading="busy" :disabled="!valid" @click="save">保存核验后的权重</el-button>
</details></template>
