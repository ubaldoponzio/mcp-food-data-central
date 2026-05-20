from fastmcp import FastMCP, Context
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from dataclasses import dataclass
from dotenv import load_dotenv
import asyncio
import json
import os
from typing import Annotated, List, Optional

from pydantic import Field

from utils import get_fdc_api_client, FoodDataCentralAPI

load_dotenv()

# Nutrient numbers considered "macros". Foundation Foods recenti hanno migrato
# l'energia da #208 ai due nuovi codici #957 (Atwater General) e #958
# (Atwater Specific). Manteniamo la cascata storica per compatibilità.
MACRO_NUTRIENT_NUMBERS = {
    "208",   # Energy (kcal) — legacy
    "957",   # Energy (Atwater General Factors)
    "958",   # Energy (Atwater Specific Factors)
    "203",   # Protein
    "204",   # Total lipid (fat)
    "205",   # Carbohydrate, by difference
    "291",   # Fiber, total dietary
    "269",   # Sugars, total
    "1003",  # Protein (newer)
    "1004",  # Total lipid (fat) (newer)
    "1005",  # Carbohydrate, by difference (newer)
    "1008",  # Energy (newer)
    "1079",  # Fiber, total dietary (newer)
    "2000",  # Total Sugars (newer)
}


def _maybe_filter_macros(food_dict: dict, macros_only: bool) -> dict:
    """Se macros_only=True, riduce foodNutrients ai soli macro principali.

    Lascia invariato tutto il resto della struttura. Funziona sia su payload
    abridged che full, perché in entrambi i casi il campo è `foodNutrients`
    e ogni nutrient espone `number` o `nutrientNumber`.
    """
    if not macros_only:
        return food_dict
    nutrients = food_dict.get("foodNutrients") or []
    filtered = []
    for n in nutrients:
        num = str(n.get("number") or n.get("nutrientNumber") or "")
        if num in MACRO_NUTRIENT_NUMBERS:
            filtered.append(n)
    food_dict["foodNutrients"] = filtered
    return food_dict


# Create a dataclass for our application context
@dataclass
class FoodDataContext:
    """Context for the Food Data Central MCP server."""
    fdc_client: FoodDataCentralAPI

@asynccontextmanager
async def fdc_lifespan(server: FastMCP) -> AsyncIterator[FoodDataContext]:
    """
    Manages the Food Data Central API client lifecycle.

    Args:
        server: The FastMCP server instance

    Yields:
        FoodDataContext: The context containing the FDC API client
    """
    # Create and return the FDC API client
    fdc_client = get_fdc_api_client()

    try:
        yield FoodDataContext(fdc_client=fdc_client)
    finally:
        # Clean up the HTTP client
        await fdc_client.close()

# Initialize FastMCP server with the Food Data Central API client as context
mcp = FastMCP(
    "food-data-central-mcp",
    instructions="MCP server for accessing USDA's FoodData Central database",
    lifespan=fdc_lifespan,
)

@mcp.tool()
async def search_foods(
    ctx: Context,
    query: Annotated[str, Field(description='Search terms to find foods (e.g., "cheddar cheese", "apple")')],
    data_type: Annotated[
        Optional[List[str]],
        Field(
            default=None,
            description='Optional filter on data type. Allowed values: "Branded", "Foundation", "Survey (FNDDS)", "SR Legacy".',
        ),
    ] = None,
    page_size: Annotated[int, Field(default=50, ge=1, le=200, description="Max results (default 50, max 200)")] = 50,
    page_number: Annotated[int, Field(default=1, ge=1, description="Page number (default 1)")] = 1,
    sort_by: Annotated[Optional[str], Field(default=None, description='Sort field (e.g., "dataType.keyword", "fdcId")')] = None,
    sort_order: Annotated[Optional[str], Field(default=None, description='Sort direction ("asc" or "desc")')] = None,
    brand_owner: Annotated[Optional[str], Field(default=None, description="Filter by brand owner (Branded only)")] = None,
    start_date: Annotated[Optional[str], Field(default=None, description="Published on/after YYYY-MM-DD")] = None,
    end_date: Annotated[Optional[str], Field(default=None, description="Published on/before YYYY-MM-DD")] = None,
) -> str:
    """Search for foods in the USDA Food Data Central database.

    This tool searches for foods using keywords and returns a list of matching food items
    with their basic information including FDC ID, description, and key nutrients.
    """
    try:
        fdc_client = ctx.request_context.lifespan_context.fdc_client
        result = await fdc_client.search_foods(
            query=query,
            data_type=data_type,
            page_size=page_size,
            page_number=page_number,
            sort_by=sort_by,
            sort_order=sort_order,
            brand_owner=brand_owner,
            start_date=start_date,
            end_date=end_date
        )
        return json.dumps(result.model_dump(), indent=2)
    except Exception as e:
        return f"Error searching foods: {str(e)}"

@mcp.tool()
async def get_food_details(
    ctx: Context,
    fdc_id: Annotated[int, Field(description="The Food Data Central ID of the food item")],
    format_type: Annotated[str, Field(default="full", description='"full" or "abridged"')] = "full",
    nutrients: Annotated[
        Optional[List[int]],
        Field(default=None, description="Optional list of nutrient IDs to include (max 25)"),
    ] = None,
    macros_only: Annotated[
        bool,
        Field(
            default=False,
            description=(
                "If True, post-filter foodNutrients to only energy/protein/carbs/fat/fiber/sugar. "
                "Drastically reduces payload size — recommended for meal plan computations."
            ),
        ),
    ] = False,
) -> str:
    """Get detailed information about a specific food item by its FDC ID.

    This tool retrieves comprehensive information about a single food item including
    all available nutrients, ingredients, and other details.
    """
    try:
        fdc_client = ctx.request_context.lifespan_context.fdc_client
        result = await fdc_client.get_food_details(
            fdc_id=fdc_id,
            format_type=format_type,
            nutrients=nutrients
        )
        payload = _maybe_filter_macros(result.model_dump(), macros_only)
        return json.dumps(payload, indent=2)
    except Exception as e:
        return f"Error getting food details: {str(e)}"

@mcp.tool()
async def get_multiple_foods(
    ctx: Context,
    fdc_ids: Annotated[List[int], Field(description="List of Food Data Central IDs (max 20)")],
    format_type: Annotated[str, Field(default="full", description='"full" or "abridged"')] = "full",
    nutrients: Annotated[
        Optional[List[int]],
        Field(default=None, description="Optional list of nutrient IDs to include (max 25)"),
    ] = None,
    macros_only: Annotated[
        bool,
        Field(
            default=False,
            description=(
                "If True, post-filter foodNutrients to only energy/protein/carbs/fat/fiber/sugar. "
                "Drastically reduces payload size — recommended for meal plan computations."
            ),
        ),
    ] = False,
) -> str:
    """Get detailed information about multiple food items by their FDC IDs.

    This tool retrieves comprehensive information about multiple food items at once.
    Useful when you need details for several foods simultaneously.
    """
    try:
        if len(fdc_ids) > 20:
            return "Error: Maximum 20 FDC IDs allowed per request"

        fdc_client = ctx.request_context.lifespan_context.fdc_client
        results = await fdc_client.get_multiple_foods(
            fdc_ids=fdc_ids,
            format_type=format_type,
            nutrients=nutrients
        )
        payload = [_maybe_filter_macros(r.model_dump(), macros_only) for r in results]
        return json.dumps(payload, indent=2)
    except Exception as e:
        return f"Error getting multiple foods: {str(e)}"

async def main():
    transport = os.getenv("TRANSPORT", "streamable-http")
    if transport in ['sse', 'streamable-http']:
        # Run the MCP server with HTTP transport (sse is deprecated but still supported)
        await mcp.run_http_async(
            transport=transport,
            host=os.getenv("HOST", "0.0.0.0"),
            port=int(os.getenv("PORT", "8050"))
        )
    else:
        # Run the MCP server with stdio transport
        await mcp.run_stdio_async()

if __name__ == "__main__":
    asyncio.run(main())
