import {test,expect} from '@playwright/test'
const id=process.env.BID_REVIEW
test('模拟审核人逐份核验证据并复算',async({page})=>{
 test.skip(!id)
 const errors:string[]=[]
 page.on('console',m=>{if(m.type()==='error')errors.push(m.type())})
 await page.goto('/')
 await page.getByRole('button',{name:/李华/}).click()
 await expect(page.getByRole('button',{name:/李华 · 切换/})).toBeVisible()
 await page.goto('/#/project/'+id)
 await expect(page.getByText('tender_02_review.pdf',{exact:true}).first()).toBeVisible()
 const input=page.locator('input[type=file]').last()
 for(const [filename,proof,clause] of [['service_proof','四班轮换','REQ-029'],['compatibility_report','联合部署及读写测试','REQ-030']]){
  const reason='模拟验收：核验'+filename+'，证明含'+proof
  if(await page.getByText(reason,{exact:true}).count())continue
  if(!await page.getByText(filename+'.pdf',{exact:true}).count())await input.setInputFiles('../data/supplementary/'+filename+'.pdf')
  const card=page.locator('section div').filter({has:page.getByText(filename+'.pdf',{exact:true})}).last()
  await expect(card).toContainText(proof)
  if(await card.getByRole('button',{name:'确认并入库'}).count())await card.getByRole('button',{name:'确认并入库'}).click()
  await expect(card).toContainText('已核验',{timeout:90000})
  await page.getByRole('combobox',{name:'复算条款'}).press('Enter')
  await page.getByRole('option',{name:new RegExp(clause)}).click()
  await page.getByPlaceholder('填写审核或变更理由').fill(reason)
  await page.getByRole('button',{name:'重新匹配'}).click()
  await expect(page.getByText(reason,{exact:true})).toBeVisible({timeout:90000})
 }
 await expect(page.getByText('待最终审核').first()).toBeVisible({timeout:240000})
 await page.screenshot({path:'../docs/reviews/live-rematched.png'})
 expect(errors).toEqual([])
})
