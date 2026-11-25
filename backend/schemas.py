from pydantic import BaseModel, ConfigDict
from typing import Optional

# ConfigDict: Configures how Pydantic handles model data.

class FileCreate(BaseModel):
    description: Optional[str] = None


class FileUpdate(BaseModel):
    description: Optional[str] = None


class FileResponse(BaseModel):
    id: int
    filename: str
    original_filename: str
    file_path: str
    content_type: str
    file_size: int
    description: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)

