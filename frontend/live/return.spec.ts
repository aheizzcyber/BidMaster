import {test,expect} from '@playwright/test'
const id=process.env.BID_RETURN
test('真实草案退回重审',async({page})=>{
 test.skip(!id)
 await page.goto('/')
 await page.getByRole('button',{name:/李华/}).click()
 await expect(page.getByRole('button',{name:/李华 · 切换/})).toBeVisible()
 await page.goto('/#/project/'+id)
 await expect(page.getByText('待最终审核').first()).toBeVisible()
 await expect(page.locator('h1')).toHaveText(/tender_0[12]_/)
 await page.getByRole('combobox',{name:'技术方案章节'}).press('Enter')
 await page.getByRole('option',{name:'服务保障方案',exact:true}).click()
 const reason='模拟复核：删除无依据的附加条件，说明故障跟踪与培训核验方法。'
 await page.getByPlaceholder('填写审核或变更理由').fill(reason)
 await page.getByRole('button',{name:'退回重写'}).click()
 await expect(page.getByText(reason,{exact:true}).first()).toBeVisible({timeout:180000})
 await expect(page.getByText('本章条款与核验依据')).toBeVisible({timeout:180000})
 await expect(page.getByText('待最终审核').first()).toBeVisible({timeout:180000})
})
