import asyncio
from app.core.orchestrator import AutopilotOrchestrator
async def loop():
    o=AutopilotOrchestrator()
    while True:
        print(o.run_once(),flush=True)
        await asyncio.sleep(60)
if __name__=="__main__": asyncio.run(loop())
