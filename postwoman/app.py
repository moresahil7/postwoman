"""GTK window hosting the HTML UI, plus the JS <-> Python bridge."""
import json
import os
import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import GLib, Gtk, WebKit2  # noqa: E402

from .api import handle  # noqa: E402
from .store import Store  # noqa: E402

UI = Path(__file__).resolve().parent / "ui"
INDEX = (UI / "index.html").as_uri()


def db_path() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(base) / "postwoman" / "postwoman.db"


def build_view(path: Path) -> WebKit2.WebView:
    store = Store(path)
    manager = WebKit2.UserContentManager()
    view = WebKit2.WebView.new_with_user_content_manager(manager)

    def reply(call_id, result):
        script = f"window.__reply({json.dumps(call_id)}, {json.dumps(result)})"
        view.evaluate_javascript(script, -1, None, None, None, None, None)
        return False

    def work(call):
        result = handle(store, call["action"], call["payload"])
        GLib.idle_add(reply, call["id"], result)

    def on_message(_manager, message):
        call = json.loads(message.get_js_value().to_string())
        threading.Thread(target=work, args=(call,), daemon=True).start()

    def on_policy(_view, decision, kind):
        # The page holds the bridge, so it must never navigate anywhere else.
        if kind in (WebKit2.PolicyDecisionType.NAVIGATION_ACTION, WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION):
            if decision.get_navigation_action().get_request().get_uri() != INDEX:
                decision.ignore()
                return True
        return False

    manager.connect("script-message-received::bridge", on_message)
    manager.register_script_message_handler("bridge")
    view.connect("decide-policy", on_policy)
    view.load_uri(INDEX)
    return view


def main():
    GLib.set_prgname("postwoman")
    GLib.set_application_name("Postwoman")
    window = Gtk.Window(title="Postwoman")
    window.set_default_size(1200, 780)
    icon = UI / "icon.svg"
    if icon.exists():
        window.set_icon_from_file(str(icon))
    window.add(build_view(db_path()))
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    Gtk.main()
