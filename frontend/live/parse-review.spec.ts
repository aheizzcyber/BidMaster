import {test,expect} from '@playwright/test'

test('真实解析待复核与页码预检',async({page})=>{
 const id=process.env.BID_PARSE_REVIEW
 test.skip(!id)
 const errors:string[]=[]
 page.on('pageerror',e=>errors.push(e.name))
 await page.goto('/')
 await page.getByRole('button',{name:/张明/}).click()
 await page.locator('input[type=file]').first().setInputFiles('../data/tenders/tender_01_normal.pdf')
 const dialog=page.getByRole('dialog')
 await expect(dialog).toContainText('预计 5 批')
 await page.getByLabel('页码范围').fill('1,3-4')
 await page.getByRole('button',{name:'预检所选页'}).click()
 await expect(dialog).toContainText('已选 3 页')
 await expect(dialog).toContainText('禁止正式导出')
 await page.getByRole('button',{name:'取消'}).click()
 await page.goto('/#/project/'+id)
 await expect(page.getByText(/解析复核 ·/)).toBeVisible()
 await expect(page.getByText(/09时30分/).first()).toBeVisible()
 await expect(page.getByRole('button',{name:'确认并进入匹配'})).toHaveCount(0)
 await page.getByRole('button',{name:/切换账号/}).click()
 await page.getByRole('button',{name:/李华/}).click()
 await expect(page.getByRole('button',{name:/李华 · 切换/})).toBeVisible()
 await page.goto('/#/project/'+id)
 await expect(page.getByRole('button',{name:'确认并进入匹配'})).toBeVisible()
 expect(errors).toEqual([])
})
