"""MCP wrapper for transcriptd. The payer's wallet key stays CLIENT-side:
set X402_PRIVATE_KEY in the MCP client config env — it never leaves this
process and is never sent anywhere except as payment signatures.

Config env:
  TRANSCRIPTD_URL   default https://transcriptd.fly.dev
  X402_PRIVATE_KEY  eth key holding USDC on Base; omit to see 402 errors
"""
import os

import httpx
from mcp.server.fastmcp import FastMCP

URL = os.environ.get("TRANSCRIPTD_URL", "https://transcriptd.fly.dev")
mcp = FastMCP("transcriptd")


def _client() -> httpx.AsyncClient:
    key = os.environ.get("X402_PRIVATE_KEY")
    if not key:
        return httpx.AsyncClient(base_url=URL, timeout=60)
    from eth_account import Account
    from x402 import x402Client
    from x402.http.clients import x402_httpx_transport
    from x402.mechanisms.evm import EthAccountSigner
    from x402.mechanisms.evm.exact import ExactEvmScheme
    xc = x402Client()
    xc.register("eip155:*", ExactEvmScheme(signer=EthAccountSigner(Account.from_key(key))))
    return httpx.AsyncClient(transport=x402_httpx_transport(xc), base_url=URL, timeout=120)


@mcp.tool()
async def get_transcript(video: str, format: str = "text", lang: str = "en") -> str:
    """YouTube transcript by URL or video id. format: text|json|srt.
    Costs $0.005 USDC via x402, charged ONLY on a delivered transcript."""
    async with _client() as c:
        r = await c.get("/transcript", params={"video": video, "format": format, "lang": lang})
        if r.status_code != 200:
            return f"error {r.status_code}: {r.text[:300]}"
        return r.text


@mcp.tool()
async def get_video_metadata(video: str) -> str:
    """YouTube video metadata (title, channel, duration, caption languages).
    Costs $0.002 USDC via x402."""
    async with _client() as c:
        r = await c.get("/metadata", params={"video": video})
        if r.status_code != 200:
            return f"error {r.status_code}: {r.text[:300]}"
        return r.text


if __name__ == "__main__":
    mcp.run()
