"""Apify actor wrapper. Charges the 'transcript' PPE event per SUCCESS only —
failures are pushed uncharged. PPE prices are set in Apify Console
(Monetization -> Pay per event), not in code: event 'transcript' = $0.005.
"""
import asyncio

from apify import Actor

from app import core


async def main():
    async with Actor:
        inp = await Actor.get_input() or {}
        videos = inp.get("videos") or []
        fmt = inp.get("format", "json")
        lang = inp.get("lang", "en")

        # datacenter IPs get bot-checked by YouTube (observed 2026-07-13);
        # residential proxy is billed to the caller as platform usage
        proxy_cfg = None
        if inp.get("useResidentialProxy", True):
            proxy_cfg = await Actor.create_proxy_configuration(groups=["RESIDENTIAL"])

        for video in videos:
            proxy_url = await proxy_cfg.new_url() if proxy_cfg else None
            try:
                t = core.get_transcript(video, lang, proxy_url)
            except Exception as e:
                await Actor.push_data(
                    {"video": video, "ok": False, "error": str(e)[:300]})
                continue
            item = {"video": video, "ok": True, "video_id": t["video_id"],
                    "language": t["language"], "source": t["source"]}
            if fmt == "json":
                item["segments"] = t["segments"]
            item["transcript"] = (core.to_srt if fmt == "srt" else core.to_text)(t["segments"])
            result = await Actor.push_data(item, "transcript")
            if getattr(result, "event_charge_limit_reached", False):
                Actor.log.warning("charge limit reached, stopping")
                break


if __name__ == "__main__":
    asyncio.run(main())
