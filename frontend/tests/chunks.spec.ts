import {test,expect} from '@playwright/test'

test('分块详情显示实际字符数，含换行和扩展汉字',async({page})=>{
 await page.route('**/api/materials',route=>route.fulfill({json:[{
   key:'TEST',title:'分块样例',category:'history',facts:{},chunks:[
     {page:1,offset:0,text:'企业资料'},
     {page:5,offset:824,text:'中\n𠀀'}
   ]
 }]}))
 await page.goto('/')
 await page.getByRole('button',{name:/张明/}).click()
 await page.getByRole('link',{name:'企业知识库'}).click()
 await page.getByRole('button',{name:'分块详情'}).click()
 const drawer=page.getByRole('dialog')
 await expect(drawer).toContainText('第 1 页 · 本段共 4 个字符')
 await expect(drawer).toContainText('第 5 页 · 本段共 3 个字符')
})
