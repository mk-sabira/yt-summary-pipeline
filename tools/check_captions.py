import sys

from youtube_transcript_api import YouTubeTranscriptApi

from src.video import extract_video_id

url = sys.argv[1]
video_id = extract_video_id(url)
try:
    tracks = list(YouTubeTranscriptApi().list(video_id))
except Exception as e:
    print(f"{video_id}: {type(e).__name__} (no captions, or video unavailable)")
    sys.exit(0)

print(f"{video_id}: {len(tracks)} caption track(s)")
for t in tracks:
    kind = "auto-generated" if t.is_generated else "manual"
    print(f"  {t.language_code} ({kind})")
