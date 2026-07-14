"""x402 payment gating (Coinbase x402 v2.x). SEPARABLE — zero transcriptd
imports. H2 (verifyd) copies this file unchanged.

Mainnet ("base") requires CDP_API_KEY_ID / CDP_API_KEY_SECRET env vars for the
CDP facilitator. Testnet ("base-sepolia") uses the free x402.org facilitator.
The service only ever names a receiving address — it never holds a key.
"""
from x402 import x402ResourceServer
from x402.http import FacilitatorConfig, HTTPFacilitatorClient
from x402.http.middleware.fastapi import payment_middleware
from x402.mechanisms.evm.exact import ExactEvmServerScheme

CAIP2 = {"base": "eip155:8453", "base-sepolia": "eip155:84532"}


def _facilitator_config(network: str) -> FacilitatorConfig:
    if network == "base":
        # CDP facilitator: server auth via CDP_API_KEY_ID / CDP_API_KEY_SECRET env
        from cdp.x402 import create_facilitator_config
        return create_facilitator_config()
    return FacilitatorConfig(url="https://x402.org/facilitator")


def add_x402(app, routes: dict[str, float], wallet_addr: str,
             network: str = "base", description: str = ""):
    """routes: {"/path": price_usd}. Settles only after handler returns 2xx."""
    facilitator = HTTPFacilitatorClient(_facilitator_config(network))
    server = x402ResourceServer(facilitator)
    server.register("eip155:*", ExactEvmServerScheme())

    config = {
        f"GET {path}": {
            "accepts": {
                "scheme": "exact",
                "payTo": wallet_addr,
                "price": f"${price}",
                "network": CAIP2[network],
            },
            # indexed by Bazaar semantic search — this is listing copy
            "description": description,
        }
        for path, price in routes.items()
    }
    mw = payment_middleware(config, server)

    @app.middleware("http")
    async def x402_gate(request, call_next):
        return await mw(request, call_next)
