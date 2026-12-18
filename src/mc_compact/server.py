"""Shared MCP tools and local stdio entry point for Compact recipes."""

import asyncio
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field, StrictBool

from . import account
from .recipes import Locale, Recipe

WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False)
Id = Annotated[int, Field(gt=0, strict=True)]


async def create_recipe(recipe: Recipe) -> dict[str, Any]:
    """Save a new Compact draft in the signed-in Lidl account. Use en-US for the English catalogue even for Greek instructions. Use g and tbsp for units. Return the draft ID for private publication."""
    return await asyncio.to_thread(account.create, recipe)


async def publish_private(
    recipe_id: Id, confirmed: StrictBool, locale: Locale = "en-US"
) -> dict[str, Any]:
    """After user approval, privately publish a reviewed Compact draft. Cannot revert to draft."""
    if confirmed is not True:
        raise ValueError("Review the draft and confirm private publication first.")
    return await asyncio.to_thread(account.publish_private, recipe_id, locale)


def build_server(**settings) -> FastMCP:
    server = FastMCP("Monsieur Cuisine Compact", **settings)
    server.add_tool(create_recipe, annotations=WRITE)
    server.add_tool(
        publish_private, annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True)
    )
    return server


def main():
    build_server().run(transport="stdio")


if __name__ == "__main__":
    main()
