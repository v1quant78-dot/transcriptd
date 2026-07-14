import os

import yt_dlp.version
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse

from . import core, usage

PROXY = os.environ.get("PROXY_URL")
PRICES = {"/transcript": 0.005, "/metadata": 0.002}

GUARANTEE = ("YouTube transcript API for agents. Pays only on delivered "
             "transcript: no captions or dead video = HTTP 404 = no charge. "
             "Reliable at 1,000 videos/day. JSON/text/SRT with timestamps.")

app = FastAPI(title="transcriptd", docs_url=None, redoc_url=None)

# ponytail: self-exit daily so Fly restarts us and the CMD re-runs
# `pip install -U yt-dlp` — stale yt-dlp silently fails all transcripts
if os.environ.get("FLY_APP_NAME"):
    import threading
    threading.Timer(86400, lambda: os._exit(0)).start()


async def usage_log(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path in PRICES:
        # v2 header is PAYMENT-SIGNATURE (v1 legacy: X-PAYMENT); a failed
        # settlement downgrades 200 -> 402 before we see it (we log outermost)
        had_payment = ("payment-signature" in request.headers
                       or "x-payment" in request.headers)
        paid = response.status_code == 200 and had_payment
        usage.log(
            endpoint=path,
            video_id=request.query_params.get("video", ""),
            status=response.status_code,
            paid=paid,
            revenue_usd=PRICES[path] if paid else 0.0,
            payer_addr=getattr(request.state, "payer_addr", ""),
        )
    return response


def _run(fn, *args):
    try:
        return fn(*args)
    except core.BadInput as e:
        raise HTTPException(400, str(e))
    except core.VideoUnavailable as e:
        raise HTTPException(404, f"video unavailable (not charged): {e}")
    except core.NoCaptions as e:
        raise HTTPException(404, f"no captions (not charged): {e}")
    except Exception:
        raise HTTPException(502, "upstream failure (not charged)")


@app.get("/")
def index():
    return {
        "service": "transcriptd",
        "description": GUARANTEE,
        "endpoints": {
            "GET /transcript?video={url|id}&format={json|text|srt}&lang=en":
                f"${PRICES['/transcript']}/call",
            "GET /metadata?video={url|id}": f"${PRICES['/metadata']}/call",
        },
        "payment": "x402 (USDC on Base)",
    }


@app.get("/healthz")
def healthz():
    return {"ok": True, "yt_dlp": yt_dlp.version.__version__}


@app.get("/transcript")
def transcript(video: str, format: str = "json", lang: str = "en"):
    if format not in ("json", "text", "srt"):
        raise HTTPException(400, "format must be json, text, or srt")
    t = _run(core.get_transcript, video, lang, PROXY)
    if format == "text":
        return PlainTextResponse(core.to_text(t["segments"]))
    if format == "srt":
        return PlainTextResponse(core.to_srt(t["segments"]))
    t["text"] = core.to_text(t["segments"])
    return t


@app.get("/metadata")
def metadata(video: str):
    return _run(core.get_metadata, video, PROXY)


# x402 gating: no-op unless WALLET_ADDR is set, so dev/tests run free
if os.environ.get("WALLET_ADDR"):
    from .billing import add_x402
    add_x402(app, routes=PRICES, wallet_addr=os.environ["WALLET_ADDR"],
             network=os.environ.get("X402_NETWORK", "base"),
             description=GUARANTEE)

# registered LAST = runs OUTERMOST, so it sees the post-settlement status
app.middleware("http")(usage_log)
