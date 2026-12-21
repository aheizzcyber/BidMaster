"""本机单进程入口，兼容 Windows 上 psycopg 的异步连接。"""
import os
os.environ.setdefault('OMP_NUM_THREADS','2')
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
import argparse
import asyncio
import uvicorn

from bidmaster.api import create_app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8000)
    server = uvicorn.Server(uvicorn.Config(
        create_app(), host="127.0.0.1", port=parser.parse_args().port, proxy_headers=False, access_log=False
    ))
    asyncio.run(server.serve(), loop_factory=asyncio.SelectorEventLoop)
