import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def test_stdio(tmp_path):
    async def check():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mc_compact.server"],
            env={"XDG_CONFIG_HOME": str(tmp_path), "MC_SESSION_FILE": str(tmp_path / "missing")},
        )
        async with stdio_client(params) as streams, ClientSession(*streams) as client:
            await client.initialize()
            assert {t.name for t in (await client.list_tools()).tools} == {
                "create_recipe",
                "publish_private",
            }
            recipe = {
                "title": "Test",
                "servings": 1,
                "total_minutes": 2,
                "preparation_minutes": 1,
                "ingredients": [{"name": "Water"}],
                "steps": [{"instruction": "Weigh", "settings": {"weight_g": 100}}],
            }
            create = await client.call_tool("create_recipe", {"recipe": recipe})
            assert create.isError and "Sign in with" in create.content[0].text
            publish = await client.call_tool(
                "publish_private", {"recipe_id": 1, "confirmed": False}
            )
            assert publish.isError and "Review the draft" in publish.content[0].text

    asyncio.run(check())
