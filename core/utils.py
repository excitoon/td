import asyncio


async def wait_one(*tasks: asyncio.Task):
    done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    job: asyncio.Task
    for job in pending:
        job.cancel()
    for job in done:
        job.result()
