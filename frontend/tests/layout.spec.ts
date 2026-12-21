import {test,expect} from '@playwright/test'
test('工作台三种视口、断流恢复、空文件与键盘回焦',async({page})=>{
 const errors:string[]=[]
 page.on('console',msg=>{if(msg.type()==='error'&&!msg.text().includes('Failed to load resource'))errors.push(msg.text())})
 page.on('pageerror',e=>errors.push(e.message))
 await page.goto('/')
 await page.getByRole('button',{name:/张明/}).click()
 const file=page.locator('input[type=file]').first()
 await file.setInputFiles({name:'blank.pdf',mimeType:'application/pdf',buffer:Buffer.from('')})
 await expect(page.getByText('文件为空')).toBeVisible()
 let attempts=0
 await page.route('**/events?after=*',route=>++attempts===1?route.abort():route.continue())
 await file.setInputFiles('tests/sample.pdf')
 await page.getByRole('button',{name:'确认解析'}).click({timeout:8000})
 await page.waitForURL('**/#/project/*')
 await expect(page.getByText('核验条款').first()).toBeVisible({timeout:15000})
 expect(attempts).toBeGreaterThan(1)
 await page.getByRole('combobox',{name:'匹配状态'}).press('Enter')
 await page.getByRole('option',{name:'不满足',exact:true}).click()
 await expect(page.getByRole('button',{name:'查看证据'})).toHaveCount(1)
 await expect(page.getByText('文件为空')).toBeHidden()
 for(const [width,height] of [[1366,768],[1920,1080],[390,844]]){
 await page.setViewportSize({width,height})
 await page.screenshot({path:'../docs/reviews/edge-'+width+'.png',fullPage:true})
 expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
 }
 const detail=page.getByRole('button',{name:'查看证据'})
 await detail.focus();await page.keyboard.press('Enter')
 await expect(page.getByRole('dialog')).toContainText('CERT-002')
 await expect(page.getByRole('dialog')).toContainText('否决依据')
 await expect(page.getByRole('dialog')).toContainText('强制要求')
 await page.keyboard.press('Escape')
 await expect(detail).toBeFocused()
 expect(errors).toEqual([])
})



