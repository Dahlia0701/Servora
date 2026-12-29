import os
import pytest
from db import Store
from seed import seed

# Tests must never send customer fixtures or errors to a real tracing account.
os.environ["LANGSMITH_TRACING"]="false"

DAY="2030-01-02"

@pytest.fixture
def store():
    db=Store(offline=True)
    seed(db,DAY)
    yield db
    db.close()
