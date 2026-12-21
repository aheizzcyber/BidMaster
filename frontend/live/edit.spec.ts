import {test,expect} from '@playwright/test'
test('模拟售前修订并复审全部章节',async({page})=>{
 test.skip(!process.env.BID_EDITS)
 const {id,version,changes}=JSON.parse(process.env.BID_EDITS!)
 await page.goto('/')
 await page.getByRole('button',{name:/张明/}).click()
 await expect(page.getByRole('button',{name:/张明 · 切换/})).toBeVisible()
 await page.goto('/#/project/'+id)
 await expect(page.locator('h1')).toHaveText(/tender_0[12]_/)
 await expect(page.getByText('版本 V'+version+' ·').first()).toBeVisible()
 await page.getByRole('button',{name:'编辑章节'}).click()
 for(const [title,body] of Object.entries(changes)){
  await page.getByRole('combobox',{name:'技术方案章节'}).press('Enter')
  await page.getByRole('option',{name:title,exact:true}).click()
  await page.getByLabel('修订章节').fill(String(body))
 }
 await page.getByPlaceholder('填写审核或变更理由').fill('模拟验收：按证据修订并删除未经核验的承诺，复审全部章节。')
 await page.getByRole('button',{name:'提交修订并重审'}).click()
 await expect(page.getByText('版本 V'+(version+2)+' ·').first()).toBeVisible({timeout:180000})
 await expect(page.getByText('待最终审核').first()).toBeVisible()
})
