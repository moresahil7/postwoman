"""Actions the UI can invoke. Always returns {"ok": ..}; never raises."""
from .client import send
from .curl import parse_curl


def handle(store, action: str, payload: dict) -> dict:
    actions = {
        "list": store.list_collections,
        "create_collection": store.create_collection,
        "rename_collection": store.rename_collection,
        "delete_collection": store.delete_collection,
        "save_request": store.save_request,
        "delete_request": store.delete_request,
        "parse_curl": parse_curl,
        "send": send,
    }
    try:
        if action not in actions:
            raise ValueError(f"Unknown action: {action}")
        return {"ok": True, "data": actions[action](**payload)}
    except Exception as e:
        return {"ok": False, "error": str(e) or type(e).__name__}
