from uuid import UUID

from pydantic import BaseModel, Field


class ModeChangerResponse(BaseModel):
    id: UUID
    full_name: str | None = Field(
        description="The person's name; `null` when their account no longer exists."
    )
