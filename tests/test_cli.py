import os
import subprocess
import sys

import pytest
from conftest import EMAIL, PASSWORD, Api, sign_up


def run(folder, *args, say=""):
    env = {**os.environ, "MEMESERVER_DATA": str(folder / "data"), "MEMESERVER_STORE": str(folder / "store")}
    cmd = [sys.executable, "-m", "meme_server.cli", *args]
    return subprocess.run(cmd, env=env, input=say, capture_output=True, text=True, timeout=30)


def test_keys_and_passwords_from_the_terminal(serve, tmp_path):
    http = serve()
    api = sign_up(http)
    p = run(tmp_path, "create-key", "--email", EMAIL.upper(), "--name", "terminal", "--scope", "read")
    assert p.returncode == 0 and p.stdout.startswith("mmk_"), p.stderr
    assert Api(http, p.stdout.strip())("GET", "/me")["email"] == EMAIL
    assert "No account" in run(tmp_path, "create-key", "--email", "maya@example.com", "--name", "x").stderr

    short = run(tmp_path, "reset-password", "--email", EMAIL, say="short\n")
    assert short.returncode and "10 characters" in short.stderr
    p = run(tmp_path, "reset-password", "--email", EMAIL, say="a-brand-new-one\n")
    assert p.returncode == 0 and "Done" in p.stdout, p.stderr
    api("GET", "/me", 401)
    signed_in = [http.post("/api/v1/auth/login", json={"email": EMAIL, "password": x}).status_code for x in (PASSWORD, "a-brand-new-one")]
    assert signed_in == [401, 200]


@pytest.mark.skipif(os.getuid() == 0, reason="root can write anywhere")
def test_a_folder_it_cant_write_to(tmp_path):
    (tmp_path / "store").mkdir(mode=0o500)
    p = run(tmp_path, "serve")
    assert p.returncode == 1 and "Give that folder to user id" in p.stderr and "Traceback" not in p.stderr


def test_before_there_is_a_server(tmp_path):
    p = run(tmp_path, "create-key", "--email", EMAIL, "--name", "x")
    assert p.returncode == 1 and "make an account first" in p.stderr, p.stderr
