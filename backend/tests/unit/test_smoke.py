import app


def test_app_package_imports():
    assert app.__doc__ == "jongstocken backend."


def test_tests_cannot_reach_the_internet():
    import socket

    import pytest

    with pytest.raises(RuntimeError, match="must not use the network"):
        socket.create_connection(("93.184.216.34", 443), timeout=1)
