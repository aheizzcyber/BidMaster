import {test,expect} from '@playwright/test'
test('接受风险只允许内部评估', async({page,request})=>{
 const id=process.env.BID_INTERNAL
 test.skip(!id)
 const login=await request.post('/api/login',{data:{username:'engineer',demo:true}})
 const headers={Authorization:'Bearer '+(await login.json()).token}
 const path='/api/projects/'+id
 const before=await (await request.get(path,{headers})).json()
 expect(before.filename).toBe('tender_03_critical.pdf')
 expect(before.stage).toBe('WAITING_RISK_REVIEW')
 expect(before.payload.matches.some((m:{level:string})=>m.level==='CRITICAL')).toBeTruthy()
 await page.goto('/')
 await page.getByRole('button',{name:/李华/}).click()
 await expect(page.getByRole('button',{name:/李华 · 切换/})).toBeVisible()
 await page.goto('/#/project/'+id)
 await page.getByPlaceholder('填写审核或变更理由').fill('模拟审核：仅限内部风险评估，不得正式出具。')
 await page.getByRole('button',{name:'接受风险'}).click()
 await expect(page.getByText('待最终审核').first()).toBeVisible({timeout:220000})
 const after=await (await request.get(path,{headers})).json()
 expect(after.payload.matches).toEqual(before.payload.matches)
 expect(after.payload.advice).toBe('不建议投标')
 for(const kinds of ['proposal','all']){
  for(const formal of [true,false]){
   const r=await request.get(path+'/export',{headers,params:{version:after.version,kinds,formal}})
   expect(r.status()).toBe(formal?409:200)
  }
 }
 await expect(page.getByRole('button',{name:'正式导出'})).toBeDisabled()
})
