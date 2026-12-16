"""One-time helper: get a Google OAuth refresh token for Drive upload (free).

Steps:
1. Google Cloud Console -> APIs & Services -> Enable "Google Drive API".
2. Create OAuth client ID (Desktop app) — free.
3. Run: GOOGLE_CLIENT_ID=... GOOGLE_CLIENT_SECRET=... python scripts/get_refresh_token.py
4. Open the printed URL in a browser, approve, paste the redirect code back.
5. Add the printed refresh token (and client id/secret) to GitHub repo Secrets.
"""

import json
import os
import sys
import urllib.parse
import urllib.request

REDIRECT_URI = "urn:ietf:wg:oauth:2.0:oob"
SCOPES = "https://www.googleapis.com/auth/drive.file"


def main():
    client_id = os.environ["GOOGLE_CLIENT_ID"]
    client_secret = os.environ["GOOGLE_CLIENT_SECRET"]
    auth_url = (
        "https://accounts.google.com/o/oauth2/v2/auth?"
        + urllib.parse.urlencode({
            "client_id": client_id,
            "redirect_uri": REDIRECT_URI,
            "response_type": "code",
            "scope": SCOPES,
            "access_type": "offline",
            "prompt": "consent",
        })
    )
    print("1. 브라우저에서 아래 URL을 열고 승인하세요:\n")
    print(auth_url, "\n")
    code = input("2. 표시된 승인 코드를 붙여넣으세요: ").strip()
    data = urllib.parse.urlencode({
        "client_id": client_id,
        "client_secret": client_secret,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": REDIRECT_URI,
    }).encode()
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=data, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        result = json.loads(resp.read().decode("utf-8"))
    if "refresh_token" not in result:
        print("refresh_token이 응답에 없습니다. prompt=consent로 재시도하세요.", file=sys.stderr)
        sys.exit(1)
    print("\n3. GitHub 저장소 Secrets에 등록할 값:")
    print(f"   GOOGLE_CLIENT_ID={client_id}")
    print(f"   GOOGLE_CLIENT_SECRET=(발급받은 시크릿)")
    print(f"   GOOGLE_REFRESH_TOKEN={result['refresh_token']}")


if __name__ == "__main__":
    main()
