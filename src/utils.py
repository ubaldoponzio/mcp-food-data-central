import httpx
import os
from typing import Optional, List, Dict, Any
from pydantic import BaseModel


class FoodNutrient(BaseModel):
    nutrientId: int
    nutrientName: str
    nutrientNumber: str
    unitName: str
    value: float


class FoodSearchResult(BaseModel):
    fdcId: int
    description: str
    dataType: str
    gtinUpc: Optional[str] = None
    publishedDate: str
    brandOwner: Optional[str] = None
    ingredients: Optional[str] = None
    servingSize: Optional[float] = None
    servingSizeUnit: Optional[str] = None
    foodNutrients: List[FoodNutrient] = []


class SearchResponse(BaseModel):
    foods: List[FoodSearchResult]
    totalHits: int
    currentPage: int
    totalPages: int
    pageSize: Optional[int] = None


class FoodDetailResponse(BaseModel):
    fdcId: int
    description: str
    dataType: str
    gtinUpc: Optional[str] = None
    publishedDate: str
    brandOwner: Optional[str] = None
    ingredients: Optional[str] = None
    servingSize: Optional[float] = None
    servingSizeUnit: Optional[str] = None
    foodNutrients: List[FoodNutrient] = []


class FoodDataCentralAPI:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://api.nal.usda.gov/fdc/v1"
        self.client = httpx.AsyncClient()
    
    async def search_foods(
        self,
        query: str,
        data_type: Optional[List[str]] = None,
        page_size: int = 50,
        page_number: int = 1,
        sort_by: Optional[str] = None,
        sort_order: Optional[str] = None,
        brand_owner: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> SearchResponse:
        """Search for foods using the FDC API"""
        params = {
            "api_key": self.api_key,
            "query": query,
            "pageSize": page_size,
            "pageNumber": page_number
        }
        
        if data_type:
            params["dataType"] = data_type
        if sort_by:
            params["sortBy"] = sort_by
        if sort_order:
            params["sortOrder"] = sort_order
        if brand_owner:
            params["brandOwner"] = brand_owner
        if start_date:
            params["startDate"] = start_date
        if end_date:
            params["endDate"] = end_date
            
        response = await self.client.get(
            f"{self.base_url}/foods/search",
            params=params
        )
        response.raise_for_status()
        return SearchResponse(**response.json())
    
    async def get_food_details(
        self,
        fdc_id: int,
        format_type: str = "full",
        nutrients: Optional[List[int]] = None
    ) -> FoodDetailResponse:
        """Get detailed information about a specific food item"""
        params = {
            "api_key": self.api_key,
            "format": format_type
        }
        
        if nutrients:
            params["nutrients"] = ",".join(map(str, nutrients))
            
        response = await self.client.get(
            f"{self.base_url}/food/{fdc_id}",
            params=params
        )
        response.raise_for_status()
        return FoodDetailResponse(**response.json())
    
    async def get_multiple_foods(
        self,
        fdc_ids: List[int],
        format_type: str = "full",
        nutrients: Optional[List[int]] = None
    ) -> List[FoodDetailResponse]:
        """Get detailed information about multiple food items"""
        params = {
            "api_key": self.api_key,
            "fdcIds": ",".join(map(str, fdc_ids)),
            "format": format_type
        }
        
        if nutrients:
            params["nutrients"] = ",".join(map(str, nutrients))
            
        response = await self.client.get(
            f"{self.base_url}/foods",
            params=params
        )
        response.raise_for_status()
        data = response.json()
        return [FoodDetailResponse(**item) for item in data]
    
    async def close(self):
        """Close the HTTP client"""
        await self.client.aclose()


def get_fdc_api_client() -> FoodDataCentralAPI:
    """Create and return a Food Data Central API client"""
    api_key = os.getenv("USDA_API_KEY")
    if not api_key:
        raise ValueError("USDA_API_KEY environment variable is required")
    return FoodDataCentralAPI(api_key)