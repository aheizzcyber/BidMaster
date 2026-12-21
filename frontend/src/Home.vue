<script setup lang="ts">
import {onMounted,onUnmounted,ref} from 'vue'
import type {ECharts} from 'echarts'
import {api,stage,risk} from './api'
const jobs=ref<any[]>([]),a=ref<HTMLElement>(),b=ref<HTMLElement>()
const charts:ECharts[]=[]
function resize(){charts.forEach(c=>c.resize())}
onMounted(async()=>{
 try{jobs.value=(await api.get('/projects')).data}catch{return}
 const {init}=await import('echarts')
 if(!a.value||!b.value)return
 for(const [i,el] of [a.value,b.value].entries()){
 const counts:Record<string,number>={}
 for(const j of jobs.value)for(const m of j.metrics){
 const k=i?risk[m.level]:m.status
 counts[k]=(counts[k]||0)+1
 }
 if(!Object.keys(counts).length){el.innerText='暂无匹配数据';continue}
 const c=init(el);charts.push(c)
 c.setOption({tooltip:{},legend:{bottom:0},series:[{type:'pie',radius:['40%','65%'],center:['50%','42%'],label:{show:false},data:Object.entries(counts).map(([name,value])=>({name,value,itemStyle:{color:({'致命':'#b62935','高':'#db6917','中':'#d5a218','低':'#128374'} as Record<string,string>)[name]}}))}]})
 }
 window.addEventListener('resize',resize)
})
onUnmounted(()=>{window.removeEventListener('resize',resize);charts.forEach(c=>c.dispose())})
</script>
<template><article><h1>工作台</h1><section class="row">
<strong>投标项目 {{jobs.length}}</strong><strong>分析中 {{jobs.filter(j=>j.active).length}}</strong>
<strong>待审核 {{jobs.filter(j=>j.stage.startsWith('WAITING')).length}}</strong>
<strong>高风险项目 {{jobs.filter(j=>j.metrics.some((m:any)=>['HIGH','CRITICAL'].includes(m.level))).length}}</strong>
<router-link to="/">新建项目 →</router-link></section>
<div class="charts"><section><h2>能力匹配分布</h2><div style="height:260px" ref="a"></div></section>
<section><h2>风险等级分布</h2><div style="height:260px" ref="b"></div></section></div>
<section><h2>最近项目</h2><p v-if="!jobs.length">暂无项目</p><p v-for="j in jobs.slice(0,6)" :key="j.project_id" class="row"><router-link :to="'/project/'+j.project_id">{{j.filename}}</router-link>{{stage[j.stage]}}</p></section></article></template>
<style>.charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(340px,100%),1fr));gap:16px}</style>

