<script setup lang="ts">
import {ref,shallowRef,onMounted,onUnmounted,watch,nextTick} from 'vue'
import {getDocument,GlobalWorkerOptions,type PDFDocumentProxy,type RenderTask} from 'pdfjs-dist'
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import {api} from './api'
GlobalWorkerOptions.workerSrc=workerUrl
const props=defineProps<{url:string;initialPage?:number}>()
const canvas=ref<HTMLCanvasElement>(),holder=ref<HTMLElement>(),number=ref(props.initialPage||1)
const document=shallowRef<PDFDocumentProxy>(),error=ref(''),busy=ref(false)
let rendering:RenderTask|undefined,disposed=false,drawSerial=0
let loading:ReturnType<typeof getDocument>|undefined
const rendered=ref(false)
async function draw(){
 if(!document.value||!canvas.value||!Number.isInteger(number.value)||number.value<1||number.value>document.value.numPages)return
 error.value=""
 const serial=++drawSerial
 rendered.value=false
 const prior=rendering
 prior?.cancel()
 try{await prior?.promise}catch{}
 try{
  const page=await document.value.getPage(number.value)
  if(disposed||serial!==drawSerial||!canvas.value)return
  const viewport=page.getViewport({scale:1})
  const scale=Math.min(1.5,Math.max(0.3,((holder.value?.clientWidth||720)-20)/viewport.width))
  const sized=page.getViewport({scale})
  const target=canvas.value
  target.width=Math.floor(sized.width);target.height=Math.floor(sized.height)
  rendering=page.render({canvas:target,viewport:sized})
  await rendering.promise
  if(serial===drawSerial)rendered.value=true
 }catch(e:any){if(e.name!=='RenderingCancelledException'&&!disposed)error.value='当前页面渲染失败，请重新打开PDF'}
}
onMounted(async()=>{
 busy.value=true
 try{
  const response=await api.get(props.url,{responseType:'arraybuffer'})
  loading=getDocument({data:new Uint8Array(response.data)})
  const loaded=await loading.promise
  if(disposed){await loading.destroy();return}
  document.value=loaded;number.value=Math.min(Math.max(1,number.value),loaded.numPages)
  await nextTick();await draw()
 }catch{if(!disposed)error.value='PDF加载失败，请检查权限或文件状态'}
 finally{busy.value=false}
})
watch(number,async()=>{if(document.value)await draw()})
onUnmounted(()=>{disposed=true;rendering?.cancel();void loading?.destroy()})
</script>
<template><div ref="holder" v-loading="busy">
<el-alert v-if="error" :title="error" type="error" :closable="false"/>
<div v-if="document" class="row"><el-button :disabled="number<=1" @click="number--">上一页</el-button>
<el-input-number :model-value="number" @change="(value:number|undefined)=>number=value??1" :min="1" :max="document.numPages" aria-label="PDF页码"/>
<span>共 {{document.numPages}} 页</span><el-button :disabled="number>=document.numPages" @click="number++">下一页</el-button></div>
<p v-if="rendered" aria-live="polite">已显示第 {{number}} 页原文</p>
<canvas ref="canvas" aria-label="PDF原始页面" style="max-width:100%;display:block;margin:auto"/>
</div></template>
