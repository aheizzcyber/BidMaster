import os
os.environ.setdefault('OMP_NUM_THREADS','1')
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
os.environ.setdefault('HF_HUB_OFFLINE','1')
os.environ['BID_ENV'] = 'test'
import asyncio
import sys
from pathlib import Path
import uvicorn

if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    from test_workflow import fake_model
    from bidmaster.api import create_app
    async def boundary(prompt,schema):
        if schema.__name__=="Selection":
            return schema(quotes=[])
        return await fake_model(prompt,schema)
    app=create_app(boundary)
    asyncio.run(uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=8181,log_level="warning")).serve(),
                loop_factory=asyncio.SelectorEventLoop)

