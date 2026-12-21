import {test,expect} from '@playwright/test'
test('真实上传至人工审核',async({page})=>{
 const errors:string[]=[]
 page.on('pageerror',e=>errors.push(e.name))
 page.on('console',m=>{if(m.type()==='error') errors.push('console')})
 await page.goto('/')
 await page.getByRole('button',{name:/张明/}).click()
 const start=Date.now()
 const sse=page.waitForResponse(r=>r.url().includes('/events?')&&r.status()===200)
 await page.locator('input[type=file]').first().setInputFiles('../data/tenders/tender_01_normal.pdf')
 await page.getByRole('button',{name:'确认解析'}).click({timeout:8000})
 await page.waitForURL('**/#/project/*')
 await sse
 console.log('project',page.url().split('/').pop(),'SSE headers ms',Date.now()-start)
 await expect(page.getByText('核验条款').first()).toBeVisible({timeout:120000})
 await expect(page.getByText('待最终审核').first()).toBeVisible({timeout:280000})
 console.log('total ms', Date.now()-start)
 await page.screenshot({path:'../docs/reviews/live-normal.png'})
 expect(errors).toEqual([])
})
