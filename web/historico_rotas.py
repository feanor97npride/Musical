# Rotas do histórico de letras geradas com IA: lista, abrir e apagar (a criação fica em app.py, junto da IA).
from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException

from web import history


def build_router(check_token: Callable) -> APIRouter:
    router = APIRouter()

    @router.get("/historico", dependencies=[Depends(check_token)])
    def history_list() -> list[dict]:
        return history.list_items()

    @router.get("/historico/{item_id}", dependencies=[Depends(check_token)])
    def history_get(item_id: str) -> dict:
        item = history.get(item_id)
        if item is None:
            raise HTTPException(404, "item não encontrado no histórico")
        return item

    @router.delete("/historico/{item_id}", dependencies=[Depends(check_token)], status_code=204)
    def history_delete(item_id: str) -> None:
        if not history.remove(item_id):
            raise HTTPException(404, "item não encontrado no histórico")

    return router
