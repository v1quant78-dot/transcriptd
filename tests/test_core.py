"""Phase 0 gate — live YouTube. Run: pytest tests/test_core.py -v"""
import pytest

from app import core

# stable, famous, captioned videos
VIDEOS = [
    "dQw4w9WgXcQ",                                   # Rick Astley
    "https://www.youtube.com/watch?v=jNQXAC9IVRw",   # Me at the zoo
    "https://youtu.be/9bZkp7q19f0",                  # Gangnam Style
]


@pytest.mark.parametrize("video", VIDEOS)
def test_transcript_all_formats(video):
    t = core.get_transcript(video, lang="en")
    assert t["source"] in ("manual", "auto")
    assert len(t["segments"]) > 3  # "Me at the zoo" is 19s long
    seg = t["segments"][0]
    assert set(seg) == {"start", "dur", "text"} and seg["text"]
    assert len(core.to_text(t["segments"])) > 100
    srt = core.to_srt(t["segments"])
    assert "-->" in srt and srt.startswith("1\n")


def test_metadata():
    m = core.get_metadata("dQw4w9WgXcQ")
    assert m["title"] and m["channel"]
    assert m["duration_s"] > 100


def test_no_captions_for_bogus_lang():
    with pytest.raises(core.NoCaptions):
        core.get_transcript("dQw4w9WgXcQ", lang="xx")


def test_bad_input():
    with pytest.raises(core.BadInput):
        core.get_transcript("not a video!!!")


def test_unavailable_video():
    with pytest.raises(core.VideoUnavailable):
        core.get_transcript("aaaaaaaaaaa")  # valid shape, nonexistent
