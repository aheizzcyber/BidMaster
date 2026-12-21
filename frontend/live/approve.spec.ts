import {test,expect} from '@playwright/test'
const id=process.env.BID_APPROVE
test('模拟终审及正式下载',async({page})=>{
 test.skip(!id)
 await page.goto('/')
 await page.getByRole('button',{name:/李华/}).click()
 await expect(page.getByRole('button',{name:/李华 · 切换/})).toBeVisible()
 await page.goto('/#/project/'+id)
 await expect(page.locator('h1')).toHaveText(/tender_0[12]_/)
 await expect(page.getByText('待最终审核').first()).toBeVisible()
 await expect(page.getByRole('button',{name:'正式导出'})).toBeDisabled()
 await page.getByPlaceholder('填写审核或变更理由').fill('模拟验收：已复核矩阵及方案，仅限虚拟项目演示。')
 await page.getByRole('button',{name:'最终确认'}).click({timeout:6000})
 await expect(page.getByText('已完成').first()).toBeVisible()
 const download=page.waitForEvent('download',{timeout:15000})
 await page.getByRole('button',{name:'正式导出'}).click()
 const zip=await download
 expect(zip.suggestedFilename()).toMatch(/zip$/)
 expect(await zip.failure()).toBeNull()
 await page.screenshot({path:'../docs/reviews/approved-'+id+'.png'})
})
