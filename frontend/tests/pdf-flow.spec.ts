import {test,expect} from '@playwright/test'
import {readFileSync} from 'node:fs'

test('PDF.js 在应用内渲染授权原文并显示实际页数',async({page})=>{
 await page.route('**/api/materials',r=>r.fulfill({json:[{key:'PDF-TEST',title:'预览样本.pdf',category:'certificates',content:'文本',scope:'company',verified:true,indexed:true,facts:{},chunks:[]}]}))
 await page.route('**/api/materials/PDF-TEST/file',r=>r.fulfill({contentType:'application/pdf',body:readFileSync('tests/sample.pdf')}))
 const errors:string[]=[]
 page.on('pageerror',e=>errors.push(e.message))
 await page.goto('/')
 await page.getByRole('button',{name:/张明/}).click()
 await page.getByRole('link',{name:'企业知识库'}).click()
 await page.getByRole('button',{name:'原文',exact:true}).click()
 const dialog=page.getByRole('dialog')
 await expect(dialog).toContainText('已显示第 1 页原文',{timeout:20000})
 await expect(dialog).toContainText('共 1 页')
 await expect(dialog.getByRole('button',{name:'下一页'})).toBeDisabled()
 expect(errors).toEqual([])
})

test('Agent流程图展示实际匹配后的人工决策状态',async({page})=>{
 await page.goto('/')
 await page.getByRole('button',{name:/张明/}).click()
 await page.locator('input[type=file]').first().setInputFiles('tests/sample.pdf')
 await page.getByRole('button',{name:'确认解析'}).click()
 await expect(page.getByText('人工投标决策 · 待人工处理',{exact:true})).toBeVisible({timeout:20000})
 await expect(page.getByText('招标解析 Agent · 已完成',{exact:true})).toBeVisible()
 await page.getByRole('button',{name:'查看招标PDF原文',exact:true}).click()
 await expect(page.getByRole('dialog')).toContainText('已显示第 1 页原文',{timeout:20000})
})
