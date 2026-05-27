from pydantic import BaseModel


class ServiceTokenRequest(BaseModel):
    client_id: str
    client_secret: str
