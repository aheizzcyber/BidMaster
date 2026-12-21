<script setup lang="ts">
import {ref,onMounted,computed} from 'vue'
import {ElMessage} from 'element-plus'
import {api} from './api'
const extraFile=ref<File>()
const sensitivity=ref('internal')
const mode=ref('economy')
const props=defineProps<{material?:boolean}>()
const emit=defineEmits(['uploaded'])
const input=ref<HTMLInputElement>(),file=ref<File>(),open=ref(false),busy=ref(false)
const limits=ref<any>(),info=ref<any>(),pages=ref(''),checked=ref(''),reference=ref(false)
const cap=computed(()=>props.material?limits.value?.material_mb:limits.value?.project_mb)
const valid=computed(()=>info.value && checked.value===pages.value && !info.value.needs_range &&
 (props.material||(!info.value.history && (mode.value==='local'||sensitivity.value!=='public'||info.value.reserve<=info.value.remaining))))
onMounted(async()=>{limits.value=(await api.get('/upload-limits')).data})
async function inspect(){
 if(!file.value)return
 const requested=pages.value
 const form=new FormData()
 form.append('file',file.value)
 if(!props.material&&extraFile.value)form.append('material',extraFile.value)
 busy.value=true
 info.value=null
 try{
  info.value=(await api.post('/preflight',form,{params:{pages:requested,material:!!props.material}})).data
  checked.value=requested
  if(info.value.history)reference.value=true
  open.value=true
 }catch{}finally{busy.value=false}
}
async function choose(){
 file.value=input.value?.files?.[0]
 if(!file.value)return
 input.value!.value=''
 if(!file.value.name.toLowerCase().endsWith('.pdf')){ElMessage.error('请上传PDF文档');file.value=undefined;return}
 if(!file.value.size){ElMessage.error('文件为空');return}
 const header=new TextDecoder().decode(await file.value.slice(0,5).arrayBuffer())
 if(header!=='%PDF-'){ElMessage.error('请上传PDF文档');file.value=undefined;return}
 if(file.value.size>cap.value*1024**2){ElMessage.error('超过 '+cap.value+' MiB，请拆分文件');return}
 pages.value='';reference.value=false
 await inspect()
}
async function chooseExtra(event:Event){
 const selected=(event.target as HTMLInputElement).files?.[0]
 if(!selected){extraFile.value=undefined;return}
 if(!selected.size){ElMessage.error('文件为空');return}
 if(!selected.name.toLowerCase().endsWith('.pdf') || new TextDecoder().decode(await selected.slice(0,5).arrayBuffer())!=='%PDF-'){
  ElMessage.error('请上传PDF文档');(event.target as HTMLInputElement).value='';extraFile.value=undefined;return
 }
 extraFile.value=selected
}
async function submit(){
 if(!valid.value||!file.value)return
 const form=new FormData()
 form.append('file',file.value)
 if(!props.material&&extraFile.value)form.append('material',extraFile.value)
 busy.value=true
 try{
  const {data}=await api.post(props.material?'/materials':'/projects',form,{params:{pages:pages.value,reference:reference.value,sensitivity:sensitivity.value,mode:mode.value}})
  open.value=false
  emit('uploaded',data)
 }catch{}finally{busy.value=false}
}
</script>
<template>
<input ref="input" hidden type="file" accept=".pdf" @change="choose">
<el-button type="primary" :loading="busy" @click="input?.click()">{{material?'新增 PDF':'上传招标文件'}}</el-button>
<small v-if="cap"> 文本型 PDF · 最大 {{cap}} MiB</small>
<el-dialog v-model="open" title="确认文档用途与范围" width="min(520px,94vw)" append-to-body>
<p>{{file?.name}} · {{info?.total}} 页</p>
<template v-if="info?.history && !material"><el-alert title="检测到投标响应文件，请由管理员在企业知识库上传为历史资料" type="warning" :closable="false"/></template>
<template v-else>
<el-checkbox v-if="material" v-model="reference" :disabled="info?.history">历史响应材料，仅供参考</el-checkbox>
<div v-if="!material">
<label>运行模式</label>
<el-select v-model="mode" aria-label="运行模式">
<el-option label="智能经济模式，本地优先" value="economy"/>
<el-option label="纯本地模式，禁止外部API" value="local"/>
</el-select>
<label>资料外发级别</label>
<el-select v-model="sensitivity" aria-label="资料外发级别">
<el-option label="内部资料，仅本地处理（默认）" value="internal"/>
<el-option label="公开资料，允许按运行模式调用云端" value="public"/>
<el-option label="涉密资料，禁止外发" value="confidential"/>
</el-select>
<p>企业资料（可选，与招标文件并行解析）</p>
<input type="file" accept=".pdf" aria-label="企业资料PDF" @change="chooseExtra"/>
<small>已有公共知识库继续使用。新增资料仅当前项目可见，核验后才能作为证据。</small></div>
<p>每次最多 {{info?.limit}} 页，留空表示全部。</p>
<el-input v-model="pages" aria-label="页码范围" placeholder="例如 1-30,65-90" :disabled="busy"/>
<el-button @click="inspect" :loading="busy">预检所选页</el-button>
<template v-if="info?.selected && pages===checked">
<p v-if="!material&&(mode==='local'||sensitivity!=='public')">当前资料仅本地处理，不产生云端API费用。</p>
<p>已选 {{info.selected}} 页<span v-if="!material&&mode==='economy'&&sensitivity==='public'"> · 预计 {{info.batches}} 批 · 解析预留约 {{(info.reserve/1e6).toFixed(3)}} 元</span></p>
<small v-if="!material&&mode==='economy'&&sensitivity==='public'">剩余预算 {{(info.remaining/1e6).toFixed(3)}} 元。匹配、生成及重试另计。</small>
<el-alert v-if="!material&&mode==='economy'&&sensitivity==='public'&&info.reserve>info.remaining" title="预算不足，请缩小范围" type="error"/>
<el-alert v-if="info.partial&&!material" title="仅核验所选页，禁止正式导出" type="warning"/>
</template>
</template>
<template #footer><el-button @click="open=false">取消</el-button>
<el-button type="primary" :loading="busy" :disabled="!valid" @click="submit">{{material?'确认上传':'确认解析'}}</el-button></template>
</el-dialog>
</template>