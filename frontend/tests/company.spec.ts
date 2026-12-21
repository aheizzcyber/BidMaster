import {test,expect} from '@playwright/test'

test('企业信息由管理员维护，普通用户只读',async({page})=>{
 await page.goto('/')
 await page.getByRole('button',{name:/张明/}).click()
 await page.getByRole('link',{name:'企业设置'}).click()
 await expect(page.getByRole('textbox',{name:'企业名称',exact:true})).toBeDisabled()
 await expect(page.getByRole('button',{name:'保存企业设置'})).toHaveCount(0)
 await page.getByRole('button',{name:/切换账号/}).click()
 await page.getByRole('button',{name:/王伟/}).click()
 await page.getByRole('link',{name:'企业设置'}).click()
 await expect(page.getByRole('textbox',{name:'企业名称',exact:true})).toBeEnabled()
 await expect(page.getByRole('button',{name:'保存企业设置'})).toBeVisible()
 await expect(page.getByText(/资质、业绩及履约能力仍需有效证明/)).toBeVisible()
})
