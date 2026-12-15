"""YouTube upload (OAuth refresh-token flow; secrets CLIENT_ID, CLIENT_SECRET, REFRESH_TOKEN)."""
import os

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload


def _client():
    creds = Credentials(None, refresh_token=os.environ["REFRESH_TOKEN"],
                        token_uri="https://oauth2.googleapis.com/token",
                        client_id=os.environ["CLIENT_ID"], client_secret=os.environ["CLIENT_SECRET"],
                        scopes=["https://www.googleapis.com/auth/youtube.upload"])
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def upload(video, thumb, title, description, tags, privacy=None):
    yt = _client()
    body = {"snippet": {"title": title[:100], "description": description[:4900],
                        "tags": [t[:60] for t in tags][:30],
                        "categoryId": os.environ.get("YT_CATEGORY", "27"),
                        "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": {"privacyStatus": privacy or os.environ.get("YT_PRIVACY", "public"),
                       "selfDeclaredMadeForKids": False}}
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(video), chunksize=-1, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    vid = resp["id"]
    print("Uploaded: https://youtube.com/shorts/" + vid)
    if thumb and os.path.exists(thumb):
        try:  # custom thumbnails need a phone-verified channel
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumb), mimetype="image/jpeg")).execute()
            print("Thumbnail set")
        except Exception as e:
            print("Thumbnail not set:", e)
    return vid
