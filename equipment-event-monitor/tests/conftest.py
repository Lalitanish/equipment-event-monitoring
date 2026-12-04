
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.main as main
from app.database import Base, get_db
from app import simulator


@pytest.fixture()
def client(monkeypatch):
    # Disable background simulator generation during tests.
    monkeypatch.setattr(
        main,
        "generate_forever",
        lambda *args, **kwargs: None
    )

    # Reset simulator data before every test.
    with simulator._lock:
        for machine in simulator.MACHINES:
            simulator._rows[machine].clear()
        simulator._snapshots.clear()

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )

    TestingSession = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False
    )

    Base.metadata.create_all(engine)
    main.app.state.TestingSession = TestingSession

    def override():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override

    with TestClient(main.app) as c:
        yield c

    main.app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()
