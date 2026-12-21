import axios from 'axios'
import {defineStore} from 'pinia'
import {ElMessage} from 'element-plus'
export const auth=defineStore('auth',{
 state:()=>({user:null as null|{name:string;role:string},token:sessionStorage.getItem('token')||''}),
 actions:{logout(){this.user=null;this.token='';sessionStorage.clear()}}
})
export const api=axios.create({baseURL:'/api'})
api.interceptors.request.use(c=>{if(auth().token)c.headers.Authorization='Bearer '+auth().token;return c})
api.interceptors.response.use(r=>r,async e=>{
 if(e.response?.status===401)auth().logout()
 let detail=e.response?.data
 if(detail instanceof Blob && detail.type.includes('json')){
  try{detail=JSON.parse(await detail.text())}catch{}
 }
 const msg=detail?.detail
 const fields:Record<string,string>={reason:'核验依据或重试原因',version:'项目版本',correction:'修订内容',file:'PDF文件'}
 const validation=Array.isArray(msg)?msg.map((x:any)=>{
  const field=x.loc?.at(-1)
  return (fields[field]||field||'输入内容')+'：'+(x.type==='string_too_short'?'请填写此项':x.msg||'格式不正确')
 }).join('；'):null
 const fallback=e.response?.status===409?'项目状态已变化，请刷新后重试':e.response?'请求失败，请检查填写内容':'无法连接服务，请检查后端是否启动'
 ElMessage.error(typeof msg==='string'?msg:validation||fallback)
 return Promise.reject(e)
})
export async function stream(path:string,signal:AbortSignal,receive:(v:any)=>void){
 const res=await fetch('/api'+path,{headers:{Authorization:'Bearer '+auth().token},signal})
 if(!res.ok||!res.body)throw Error('连接失败')
 const reader=res.body.pipeThrough(new TextDecoderStream()).getReader()
 let buf=''
 while(true){
  const {value,done}=await reader.read()
  if(done)break
  buf+=value
  const lines=buf.split('\n')
  buf=lines.pop()||''
  for(const line of lines)if(line.startsWith('data:'))receive(JSON.parse(line.slice(5)))
 }
}
export const stage:Record<string,string>={WAITING_PARSE_REVIEW:'待解析复核',CREATED:'已创建',PARSING:'解析中',MATCHING:'能力匹配',WAITING_RISK_REVIEW:'待风险审核',GENERATING:'方案生成',REVIEWING:'独立审查',WAITING_FINAL_REVIEW:'待最终审核',COMPLETED:'已完成',FAILED:'执行失败',CANCELLED:'已放弃'}
export const risk:Record<string,string>={CRITICAL:'致命',HIGH:'高',MEDIUM:'中',LOW:'低'}

export const materialCategories:Record<string,string>={history:'历史响应 · 仅参考',profiles:'企业基本信息',certificates:'资质与认证',cases:'历史项目与业绩',products:'产品与服务',solutions:'技术解决方案',services:'售后与履约能力',personnel:'人员与团队',financial:'财务与信用证明',supplement:'其他证明材料'}
