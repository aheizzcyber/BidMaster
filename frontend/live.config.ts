import {defineConfig} from '@playwright/test'
export default defineConfig({testDir:'live',workers:1,timeout:420000,retries:0,use:{channel:'msedge',baseURL:'http://127.0.0.1:5182',viewport:{width:1366,height:768}},webServer:[
{command:'uv run --locked python -m bidmaster --port 8182',cwd:'..',url:'http://127.0.0.1:8182/openapi.json',timeout:90000},
{command:'npm run dev -- --port 5182 --strictPort',port:5182,env:{API_PORT:'8182'}}]})

