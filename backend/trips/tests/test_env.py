import pytest
from django.core.exceptions import ImproperlyConfigured

from config.env import load_env


def test_missing_secret_key_fails_fast_naming_the_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)
    with pytest.raises(ImproperlyConfigured, match="DJANGO_SECRET_KEY"):
        load_env(env_file=None)


def test_empty_secret_key_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DJANGO_SECRET_KEY", "")
    with pytest.raises(ImproperlyConfigured, match="DJANGO_SECRET_KEY"):
        load_env(env_file=None)


def test_invalid_value_error_does_not_echo_the_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DJANGO_SECRET_KEY", "x")
    monkeypatch.setenv("DJANGO_DEBUG", "not-a-bool-sentinel")
    with pytest.raises(ImproperlyConfigured, match="DJANGO_DEBUG") as excinfo:
        load_env(env_file=None)
    assert "not-a-bool-sentinel" not in str(excinfo.value)
    assert excinfo.value.__cause__ is None
    assert excinfo.value.__suppress_context__ is True


def test_defaults_and_allowed_hosts_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DJANGO_SECRET_KEY", "x")
    monkeypatch.delenv("DJANGO_DEBUG", raising=False)
    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", " api.example.com, ,localhost ")
    env = load_env(env_file=None)
    assert env.django_debug is False
    assert env.django_allowed_hosts == ["api.example.com", "localhost"]


@pytest.mark.parametrize("value", ["", "   "])
def test_blank_optional_vars_are_unset(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("DJANGO_SECRET_KEY", "x")
    monkeypatch.setenv("REDIS_URL", value)
    monkeypatch.setenv("HERE_API_KEY", value)
    env = load_env(env_file=None)
    assert env.redis_url is None
    assert env.here_api_key is None


def test_optional_vars_are_read_and_hidden_from_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DJANGO_SECRET_KEY", "secret-sentinel")
    monkeypatch.setenv("REDIS_URL", "redis://user:pw-sentinel@host:6379")
    monkeypatch.setenv("HERE_API_KEY", "here-sentinel")
    env = load_env(env_file=None)
    assert env.redis_url == "redis://user:pw-sentinel@host:6379"
    assert env.here_api_key == "here-sentinel"
    for sentinel in ("secret-sentinel", "pw-sentinel", "here-sentinel"):
        assert sentinel not in repr(env)
