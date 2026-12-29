"""Fictitious account for test-restore.sh: `seed` creates it through the API, `check` reads it back, `drill` runs drill-restore.sh."""

import asyncio
import json
import os
import subprocess
import sys

import httpx

import criptenv.remote_vault as remote_vault
from criptenv.api.client import CriptEnvClient
from criptenv.crypto import build_project_vault_config

EMAIL, PASSWORD = "restore-test@example.com", "Conta-Ficticia-1!"
VAULT_PASSWORD = "senha-de-cofre-ficticia"
SECRETS = {"LAB_TOKEN": "FICTICIO-token", "LAB_ACENTO": "FICTICIO çã 'aspas' #1"}


async def sign_in(url: str) -> CriptEnvClient:
    async with httpx.AsyncClient(base_url=url) as http:
        response = await http.post("/api/auth/signin", json={"email": EMAIL, "password": PASSWORD})
        response.raise_for_status()
        return CriptEnvClient(url, response.cookies["session_token"])


async def seed(url: str) -> dict:
    async with httpx.AsyncClient(base_url=url) as http:
        account = {"email": EMAIL, "password": PASSWORD, "name": "Teste", "accept_terms": True}
        (await http.post("/api/auth/signup", json=account)).raise_for_status()
        token = (await http.post("/api/auth/send-verification", json={"email": EMAIL})).json()["dev_token"]
        (await http.post("/api/auth/verify-email", json={"token": token})).raise_for_status()
    client = await sign_in(url)
    config, proof = build_project_vault_config(VAULT_PASSWORD)
    project = await client.create_project("Projeto Teste", vault_config=config, vault_proof=proof)
    vault = remote_vault.RemoteVault(client, project["id"])
    state = await vault.load_state("production")
    blobs = [await vault.encrypt_blob(k, v.encode(), state.environment.id, 1) for k, v in SECRETS.items()]
    await vault.push_state(state, blobs)
    key = await client.create_api_key(project["id"], "teste", ["read:secrets"], "production")
    return {"project": project["id"], "api_key": key["key"]}


async def check(url: str, expected: dict) -> None:
    client = await sign_in(url)
    print("login: ok")
    projects = (await client.list_projects())["projects"]
    assert [p["id"] for p in projects] == [expected["project"]], projects
    print(f"projects: {[p['name'] for p in projects]}")


def check_cli(url: str, expected: dict) -> None:
    """The way an app reads: the API key from before the disaster, through `criptenv export`."""
    env = {**os.environ, "CRIPTENV_API_URL": url, "CRIPTENV_API_KEY": expected["api_key"],
           "CRIPTENV_VAULT_PASSWORD": VAULT_PASSWORD}
    command = [sys.executable, "-m", "criptenv.cli", "export", "--format", "json", "-e", "production", "-p", expected["project"]]
    output = subprocess.run(command, env=env, check=True, capture_output=True, text=True).stdout
    assert json.loads(output) == SECRETS
    print(f"secrets: {len(SECRETS)} read and decrypted with the original API key, values match")


def drill(url: str, expected: dict, command: list[str]) -> None:
    """Run `command <project> production` with the credentials of the account and `url` as the live server."""
    env = {**os.environ, "CRIPTENV_API_URL": url, "CRIPTENV_API_KEY": expected["api_key"],
           "CRIPTENV_VAULT_PASSWORD": VAULT_PASSWORD}
    sys.exit(subprocess.run([*command, expected["project"], "production"], env=env).returncode)


if __name__ == "__main__":
    action, url, path, *command = sys.argv[1:]
    remote_vault.get_vault_password = lambda: VAULT_PASSWORD
    if action == "seed":
        with open(path, "w") as file:
            json.dump(asyncio.run(seed(url)), file)
        print("seeded")
    else:
        with open(path) as file:
            expected = json.load(file)
        if action == "drill":
            drill(url, expected, command)
        asyncio.run(check(url, expected))
        check_cli(url, expected)
