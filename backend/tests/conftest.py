import pytest

from app.core.user_auth import require_user
from app.main import app
from app.models.user import User


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "real_auth: exercise real user-session checks instead of the test override",
    )


@pytest.fixture(autouse=True)
def _override_user_auth(request):
    """Existing API tests keep working as a signed-in user unless marked real_auth."""
    if request.node.get_closest_marker("real_auth"):
        yield
        return

    def _fake_user():
        return User(
            username="testuser",
            email="testuser@example.com",
            password_hash="unused",
        )

    previous = app.dependency_overrides.get(require_user)
    app.dependency_overrides[require_user] = _fake_user
    yield
    if previous is None:
        app.dependency_overrides.pop(require_user, None)
    else:
        app.dependency_overrides[require_user] = previous
