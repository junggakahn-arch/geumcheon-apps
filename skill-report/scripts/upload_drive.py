"""Upload the daily report to Google Drive (free API, OAuth refresh token).

Required env vars (set as GitHub repo Secrets):
  GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REFRESH_TOKEN

Creates/uses a folder named by DRIVE_FOLDER (default: "AI 스킬 일일 보고").
Returns the file's view URL. Raises on failure so the caller can log it.
"""

import json
import os
import urllib.parse
import urllib.request

KST_DATE_LABEL = "AI 스킬 일일 보고"


def _post_form(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _drive_api(url, token, payload=None, content_type="application/json"):
    headers = {"Authorization": f"Bearer {token}"}
    if payload is not None:
        headers["Content-Type"] = content_type
        req = urllib.request.Request(url, data=payload, method="POST", headers=headers)
    else:
        req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = resp.read().decode("utf-8")
        return json.loads(body) if body else {}


def _access_token():
    data = _post_form("https://oauth2.googleapis.com/token", {
        "client_id": os.environ["GOOGLE_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_REFRESH_TOKEN"],
        "grant_type": "refresh_token",
    })
    return data["access_token"]


def _get_or_create_folder(token, name):
    q = urllib.parse.quote(
        "mimeType='application/vnd.google-apps.folder' and trashed=false and "
        f"name = '{name}' and 'root' in parents"
    )
    result = _drive_api(f"https://www.googleapis.com/drive/v3/files?q={q}&fields=files(id,name)", token)
    files = result.get("files", [])
    if files:
        return files[0]["id"]
    created = _drive_api(
        "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id",
        token,
        payload=json.dumps({"name": name, "mimeType": "application/vnd.google-apps.folder"}).encode(),
    )
    return created["id"]


def upload_report(report_path, date_str, folder_name=None):
    folder_name = folder_name or os.environ.get("DRIVE_FOLDER", KST_DATE_LABEL)
    token = _access_token()
    folder_id = _get_or_create_folder(token, folder_name)

    with open(report_path, "rb") as f:
        content = f.read()
    metadata = {
        "name": f"유용한 스킬 도구 일일 보고 {date_str}.md",
        "parents": [folder_id],
        "mimeType": "text/markdown",
    }
    boundary = "skillvaultboundary7f3a"
    body = (
        f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
        f"{json.dumps(metadata)}\r\n"
        f"--{boundary}\r\nContent-Type: text/markdown\r\n\r\n"
    ).encode("utf-8") + content + f"\r\n--{boundary}--".encode("utf-8")

    created = _drive_api(
        "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id",
        token, payload=body, content_type=f"multipart/related; boundary={boundary}",
    )
    return f"https://drive.google.com/file/d/{created['id']}/view"


if __name__ == "__main__":
    import sys
    print(upload_report(sys.argv[1], sys.argv[2]))
