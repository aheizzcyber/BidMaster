// 把 Mermaid 流程图渲染成 PNG 图片（供旧版 Typora 等编辑器查看）
// 用法: node scripts/render-mermaid.mjs <输入.mmd> <输出.png>
// 依赖: mermaid（npm install mermaid --no-save）+ 本机 Edge 浏览器
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { chromium } from '@playwright/test';

const [input, output] = process.argv.slice(2);
if (!input || !output) {
  console.error('用法: node scripts/render-mermaid.mjs <输入.mmd> <输出.png>');
  process.exit(1);
}

const diagram = readFileSync(resolve(input), 'utf8');
const mermaidJs = readFileSync(
  new URL('../node_modules/mermaid/dist/mermaid.min.js', import.meta.url),
  'utf8',
);

const browser = await chromium.launch({ channel: 'msedge' });
try {
  const page = await browser.newPage({
    viewport: { width: 1400, height: 2000 },
    deviceScaleFactor: 2, // 2 倍分辨率，放大不模糊
  });
  await page.setContent(
    '<!doctype html><html><head><meta charset="utf-8"></head>' +
    '<body style="margin:0;padding:16px;background:#ffffff"><div id="out"></div></body></html>',
  );
  await page.addScriptTag({ content: mermaidJs });
  await page.evaluate(async (code) => {
    mermaid.initialize({
      startOnLoad: false,
      theme: 'default',
      flowchart: { useMaxWidth: false },
      fontFamily: '"Microsoft YaHei", "PingFang SC", sans-serif',
    });
    const { svg } = await mermaid.render('flow', code);
    document.getElementById('out').innerHTML = svg;
  }, diagram);
  await page.locator('#out svg').screenshot({ path: resolve(output) });
  console.log(`已生成: ${resolve(output)}`);
} finally {
  await browser.close();
}
