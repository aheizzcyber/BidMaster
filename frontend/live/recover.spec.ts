import {test,expect} from '@playwright/test'
test('真实项目断流重连、刷新与跨项目访问拒绝',async({page,request})=>{
 await page.goto('/')
 await page.getByRole('button',{name:/王伟/}).click()
 await page.getByRole('link',{name:'投标项目'}).click()
 let attempts=0
 await page.route('**/events?after=*',route=>++attempts===1?route.abort():route.continue())
 const start=Date.now()
 if(process.env.BID_RECONNECT)await page.goto('/#/project/'+process.env.BID_RECONNECT)
 else await page.locator('input[type=file]').first().setInputFiles('../data/tenders/tender_02_review.pdf')
 if(!process.env.BID_RECONNECT)await page.getByRole('button',{name:'确认解析'}).click({timeout:8000})
 await page.waitForURL('**/#/project/*')
 const id=page.url().split('/').pop()
 await expect(page.locator('.feed').getByText('条款提取').first()).toBeVisible({timeout:15000})
 console.log('project',id,'first visible event after reconnect ms',Date.now()-start)
 expect(attempts).toBeGreaterThan(1)
 await page.reload()
 await expect(page.getByText('待风险审核').first()).toBeVisible({timeout:180000})
 const login=await request.post('/api/login',{data:{username:'engineer',demo:true}})
 const headers={Authorization:'Bearer '+(await login.json()).token}
 for(const kind of ['proposal','matrix','risk','decision','log','all']){
  for(const formal of [true,false]){
   const r=await request.get('/api/projects/'+id+'/export',{headers,params:{version:3,kinds:kind,formal}})
   expect(r.status()).toEqual(403)
  }
 }
})

