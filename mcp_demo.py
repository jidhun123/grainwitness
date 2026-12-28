"""Call the installed stdio command with the official MCP Python client."""

import asyncio
import json

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def demo():
    params = StdioServerParameters(command="grainwitness-mcp", args=["--demo"])
    async with (
        stdio_client(params) as (reader, writer),
        ClientSession(reader, writer) as client,
    ):
        await client.initialize()
        print([t.name for t in (await client.list_tools()).tools])
        for args in [
            {"contract": "fanout"},
            {"contract": "control"},
            {"contract": "fanout", "budget": 1},
        ]:
            reply = await client.call_tool("check_contract", args)
            if reply.isError:
                raise RuntimeError(reply.content)
            report = reply.structuredContent
            print(
                json.dumps(
                    {key: report[key] for key in ("contract", "outcome", "reason")}
                )
            )
            if report["outcome"] == "fail":
                print(report["evidence"]["sql"])


if __name__ == "__main__":
    asyncio.run(demo())
