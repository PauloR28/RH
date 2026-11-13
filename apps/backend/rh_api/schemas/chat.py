from __future__ import annotations

from pydantic import Field

from .common import BaseSchema


class ChatEnviarRequest(BaseSchema):
    # O limite de 4000 é conferido no serviço (mensagem clara); aqui só barra corpo absurdo antes de chegar lá.
    texto: str = Field(default="", max_length=20000)
    responde_a: int | None = None


class ChatLidoRequest(BaseSchema):
    ate_id: int | None = None
