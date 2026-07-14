"""Phase 1 gate — x402 gating on base-sepolia (free facilitator).

Full on-chain pay->settle cycle needs a funded testnet key: set TEST_PAYER_KEY
(base-sepolia USDC). Without it that one test SKIPS; the 402-challenge tests
always run.
"""
import importlib
import os
import sys

import pytest
from fastapi.testclient import TestClient

WALLET = "0x1111111111111111111111111111111111111111"


@pytest.fixture(scope="module")
def client():
    os.environ.update(WALLET_ADDR=WALLET, X402_NETWORK="base-sepolia")
    for m in ("app.main",):  # fresh import so billing wires up
        sys.modules.pop(m, None)
    main = importlib.import_module("app.main")
    with TestClient(main.app) as c:
        yield c
    del os.environ["WALLET_ADDR"]


def test_free_routes_stay_free(client):
    assert client.get("/healthz").status_code == 200
    assert client.get("/").status_code == 200


def test_unpaid_transcript_gets_402(client):
    r = client.get("/transcript", params={"video": "jNQXAC9IVRw"})
    assert r.status_code == 402
    blob = r.text + str(r.headers)
    assert WALLET.lower() in blob.lower() or "payment-required" in str(r.headers).lower()


def test_402_carries_listing_description(client):
    import base64
    import json
    r = client.get("/transcript", params={"video": "jNQXAC9IVRw"})
    req = json.loads(base64.b64decode(r.headers["payment-required"]))
    assert "Pays only on delivered" in req["resource"]["description"]
    offer = req["accepts"][0]
    assert offer["amount"] == "5000"  # $0.005 in 6-decimal USDC atomic units
    assert offer["payTo"].lower() == WALLET.lower()
    assert offer["network"] == "eip155:84532"


@pytest.mark.skipif(not os.environ.get("TEST_PAYER_KEY"),
                    reason="needs funded base-sepolia key in TEST_PAYER_KEY")
def test_full_paid_cycle_settles(client):
    import anyio
    from eth_account import Account
    from x402 import x402Client
    from x402.http.clients import x402_httpx_transport
    from x402.mechanisms.evm import EthAccountSigner
    from x402.mechanisms.evm.exact import ExactEvmScheme

    async def run():
        import httpx
        account = Account.from_key(os.environ["TEST_PAYER_KEY"])
        xc = x402Client()
        xc.register("eip155:*", ExactEvmScheme(signer=EthAccountSigner(account)))
        async with httpx.AsyncClient(
            transport=x402_httpx_transport(xc),
            base_url="http://testserver",  # ponytail: point at uvicorn for true e2e
        ) as c:
            r = await c.get("/transcript", params={"video": "jNQXAC9IVRw"})
            assert r.status_code == 200
            assert r.json()["segments"]
            # unpaid-on-failure: bogus lang must 402/404 without settling
            r2 = await c.get("/transcript", params={"video": "jNQXAC9IVRw", "lang": "xx"})
            assert r2.status_code in (402, 404)

    anyio.run(run)
