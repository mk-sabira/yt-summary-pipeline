import sys

from youtube_transcript_api import YouTubeTranscriptApi

from src.video import extract_video_id

url = sys.argv[1]
video_id = extract_video_id(url)
try:
    tracks = list(YouTubeTranscriptApi().list(video_id))
except Exception as e:
    name = type(e).__name__
    meaning = {
        "TranscriptsDisabled": "captions are disabled",
        "RequestBlocked": "YouTube blocked this network; says nothing about the captions",
        "IpBlocked": "YouTube blocked this network; says nothing about the captions",
        "VideoUnavailable": "video is private or removed",
    }.get(name, "could not check")
    print(f"{video_id}: {name} ({meaning})")
    sys.exit(0)

print(f"{video_id}: {len(tracks)} caption track(s)")
for t in tracks:
    kind = "auto-generated" if t.is_generated else "manual"
    print(f"  {t.language_code} ({kind})")
