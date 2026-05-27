from typing import List
from pydantic import BaseModel


class EmbedResponse(BaseModel):
    embeddings: List[List[float]]
