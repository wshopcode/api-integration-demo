import threading
import time

import pytest
from werkzeug.serving import make_server

from mock_crm.app import create_app
from syncer.config import get_settings
from syncer.db import Base, make_engine


class _ServerThread(threading.Thread):
    def __init__(self, app, host="127.0.0.1", port=0):
        super().__init__(daemon=True)
        self.server = make_server(host, port, app)
        self.port = self.server.server_port

    def run(self):
        self.server.serve_forever()

    def shutdown(self):
        self.server.shutdown()


@pytest.fixture()
def mock_crm(monkeypatch):
    monkeypatch.setenv("CRM_CLIENT_ID", "demo-client")
    monkeypatch.setenv("CRM_CLIENT_SECRET", "demo-secret")
    app = create_app(rate_limit_per_min=1000)
    thread = _ServerThread(app)
    thread.start()
    time.sleep(0.2)
    base_url = f"http://127.0.0.1:{thread.port}"
    yield base_url
    thread.shutdown()
    thread.join(timeout=5)


@pytest.fixture()
def db_engine():
    engine = make_engine(get_settings().database_url)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()
