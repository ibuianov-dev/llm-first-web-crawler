from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ISO_4217_PATTERN = r"^[A-Z]{3}$"


class BookMetadata(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["book"] = Field(default="book", description="Which metadata model this is.")
    category: str | None = Field(description="Category from the breadcrumbs.")
    upc: str | None = Field(description="Universal Product Code.")
    price: float | None = Field(ge=0, description="Price including tax.")
    currency: str | None = Field(pattern=ISO_4217_PATTERN, description="ISO 4217 code.")
    availability: str | None = Field(description="Availability text as shown on the page.")
    in_stock: bool | None = Field(description="Whether the book is in stock.")
    stock_count: int | None = Field(ge=0, description="Copies available.")
    rating: int | None = Field(ge=1, le=5, description="Star rating, 1 to 5.")
    review_count: int | None = Field(ge=0, description="Number of customer reviews.")
    image_url: str | None = Field(description="Absolute URL of the cover image.")


SiteMetadata = BookMetadata
