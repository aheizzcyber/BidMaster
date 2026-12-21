import {test,expect} from '@playwright/test'
for (const scenario of ['02_review','03_critical']) test('真实场景 '+scenario,async({page})=>{
 const errors:string[]=[]
 page.on('pageerror',e=>errors.push(e.name))
 page.on('console',m=>{if(m.type()==='error') errors.push(m.text().split('http')[0].slice(0,90))})
 page.on('response',r=>{if(r.status()>=400)console.log('HTTP',r.status(),new URL(r.url()).pathname)})
 await page.goto('/')
 await page.getByRole('button',{name:/张明/}).click()
 const start=Date.now()
 await page.locator('input[type=file]').first().setInputFiles('../data/tenders/tender_'+scenario+'.pdf')
 await page.getByRole('button',{name:'确认解析'}).click({timeout:8000})
 await page.waitForURL('**/#/project/*')
 await expect(page.locator('.feed').getByText('条款提取').first()).toBeVisible({timeout:10000})
 console.log(page.url().split('/').pop(),'first event ms',Date.now()-start,errors)
 await expect(page.getByText('待风险审核').first()).toBeVisible({timeout:180000})
 console.log('risk ms', Date.now()-start,errors)
 await page.screenshot({path:'../docs/reviews/live-'+scenario+'.png'})
 if(scenario==='03_critical'){
  await expect(page.getByText(/存在否决性风险/)).toBeVisible()
  await expect(page.getByRole('button',{name:'正式导出'})).toBeDisabled()
 }
 expect(errors).toEqual([])
})

