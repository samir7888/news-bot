"""Get FB_PAGE_ID and a never-expiring FB_PAGE_ACCESS_TOKEN for the Facebook Reels upload.

Run it once on your own computer (needs only:  pip install requests):

    python get_facebook_token.py

You need three things from developers.facebook.com (README -> "Facebook Reels" explains each step):
  * App ID and App Secret      (your app -> Settings -> Basic)
  * a short-lived User token   (Tools -> Graph API Explorer -> Generate Access Token, with the permissions
                                pages_show_list, pages_read_engagement, pages_manage_posts, publish_video)

What it does: swaps the short token for a 60-day one, asks Facebook for the Pages you manage (the Page token
that comes back from a long-lived user token does NOT expire), then verifies that with Facebook's token debugger.
"""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import sys

import requests

GRAPH = "https://graph.facebook.com"
NEEDED = {"pages_show_list", "pages_read_engagement", "pages_manage_posts", "publish_video"}


def _get(url: str, **params) -> dict:
    r = requests.get(url, params=params, timeout=60)
    try:
        j = r.json()
    except ValueError:
        j = {}
    if not r.ok or "error" in j:
        e = j.get("error", {})
        raise SystemExit(f"\nFacebook said no ({r.status_code}, code {e.get('code')}): {e.get('message') or r.text[:300]}")
    return j


def exchange_token(app_id: str, app_secret: str, short_token: str, version: str = "v23.0") -> str:
    """Short-lived user token -> long-lived (about 60 days) user token."""
    j = _get(f"{GRAPH}/{version}/oauth/access_token", grant_type="fb_exchange_token",
             client_id=app_id, client_secret=app_secret, fb_exchange_token=short_token)
    return j["access_token"]


def list_pages(long_token: str, version: str = "v23.0") -> list[dict]:
    pages, url, params = [], f"{GRAPH}/{version}/me/accounts", {
        "fields": "id,name,access_token,tasks", "limit": 100, "access_token": long_token}
    while url:
        j = _get(url, **params)
        pages += j.get("data", [])
        url, params = (j.get("paging") or {}).get("next"), {}
    return pages


def debug_token(app_id: str, app_secret: str, token: str, version: str = "v23.0") -> dict:
    return _get(f"{GRAPH}/{version}/debug_token", input_token=token,
                access_token=f"{app_id}|{app_secret}").get("data", {})


def describe_expiry(info: dict) -> str:
    exp = info.get("expires_at", 0)
    return "NEVER expires" if not exp else "expires " + dt.datetime.fromtimestamp(exp).strftime("%Y-%m-%d")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app-id")
    ap.add_argument("--app-secret")
    ap.add_argument("--short-token", help="short-lived User token from the Graph API Explorer")
    ap.add_argument("--page", help="part of the Page name to pick (otherwise you choose from a list)")
    ap.add_argument("--version", default="v23.0")
    a = ap.parse_args(argv)

    app_id = a.app_id or input("App ID: ").strip()
    app_secret = a.app_secret or getpass.getpass("App Secret (hidden): ").strip()
    short = a.short_token or getpass.getpass("Short-lived User token from Graph API Explorer (hidden): ").strip()

    print("\n1/3 Exchanging for a long-lived user token ...")
    long_token = exchange_token(app_id, app_secret, short, a.version)

    print("2/3 Looking up the Pages you manage ...")
    pages = list_pages(long_token, a.version)
    if not pages:
        raise SystemExit(
            "\nNo Pages came back. Usually one of these:\n"
            "  - in the Facebook login popup you did not tick your Page (Graph API Explorer: generate the token again\n"
            "    and in 'Edit settings' select the Page);\n"
            "  - the token lacks pages_show_list;\n"
            "  - the Page is owned by a Business portfolio: also add the business_management permission.")
    if a.page:
        pages = [p for p in pages if a.page.lower() in p["name"].lower()] or pages
    if len(pages) == 1:
        page = pages[0]
    else:
        print()
        for i, p in enumerate(pages, 1):
            print(f"  {i}. {p['name']}  (id {p['id']})")
        page = pages[int(input("\nWhich Page? number: ")) - 1]

    print(f"3/3 Checking the token for '{page['name']}' ...")
    info = debug_token(app_id, app_secret, page["access_token"], a.version)
    scopes = set(info.get("scopes", []))
    print(f"    expiry : {describe_expiry(info)}")
    print(f"    scopes : {', '.join(sorted(scopes)) or '(none reported)'}")
    missing = NEEDED - scopes
    if missing:
        print(f"    WARNING: missing permission(s): {', '.join(sorted(missing))} - Reels upload will fail until they are added\n"
              f"             (generate the Explorer token again with those permissions ticked).")
    if info.get("expires_at", 0):
        print("    WARNING: this token expires. Use a long-lived USER token (step 1) so the Page token never expires.")

    print("\n" + "=" * 64)
    print("Add these two as GitHub secrets (Settings -> Secrets and variables -> Actions):\n")
    print(f"FB_PAGE_ID           = {page['id']}")
    print(f"FB_PAGE_ACCESS_TOKEN = {page['access_token']}")
    print("=" * 64)
    print("Treat the token like a password: anyone holding it can post on your Page.")


if __name__ == "__main__":
    sys.exit(main())
