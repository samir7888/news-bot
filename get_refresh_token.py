# Run once on your own computer:
#   pip install google-auth-oauthlib
# Put your OAuth "Desktop app" client file next to this script as client_secret.json
from google_auth_oauthlib.flow import InstalledAppFlow

flow = InstalledAppFlow.from_client_secrets_file(
    "client_secret.json", scopes=["https://www.googleapis.com/auth/youtube.upload"]
)
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
print("\nREFRESH_TOKEN =", creds.refresh_token)
print("CLIENT_ID     =", creds.client_id)
print("CLIENT_SECRET =", creds.client_secret)