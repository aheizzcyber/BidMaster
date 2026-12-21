import {test,expect} from '@playwright/test'
test('企业问答有据与缺证',async({page})=>{
 await page.goto('/')
 await page.getByRole('button',{name:/张明/}).click()
 await page.getByRole('link',{name:'企业知识库'}).click()
 const ask=async(question:string)=>{
  await page.getByLabel('企业问题').fill(question)
  await page.getByRole('button',{name:'检索问答'}).click()
 }
 await ask('公司持有的 CMMI 认证等级与有效期是什么？')
 await expect(page.getByRole('button',{name:/CERT-002 · .*第 1 页/})).toBeVisible({timeout:75000})
 await page.screenshot({path:'../docs/reviews/live-qa.png'})
 await ask('是否有火星采矿项目')
 await expect(page.getByText('当前企业知识库中暂无充分证据')).toBeVisible({timeout:75000})
})
