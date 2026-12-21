import {defineConfig} from '@playwright/test'
export default defineConfig({testDir:'tests',workers:1,timeout:90000,use:{channel:'msedge',baseURL:'http://127.0.0.1:5181',viewport:{width:1366,height:768}},webServer:[
{command:'"../.venv/Scripts/python.exe" ../tests/integration/browser_app.py',url:'http://127.0.0.1:8181/openapi.json',timeout:90000},
{command:'npm run dev -- --port 5181 --strictPort',port:5181,env:{API_PORT:'8181'}}]})

