#!/usr/bin/env python3
"""Writes videos.json (YouTube feed, no key needed) and vertical.json
(Google Drive folder, needs the DRIVE_API_KEY secret).

The GitHub Action runs this before every deploy.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

CHANNEL_ID = os.environ.get("CHANNEL_ID", "UCUtd2SHjXu9aiCNgktUU9Gg")
FEED_URL = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"

DRIVE_FOLDER_ID = os.environ.get("DRIVE_FOLDER_ID", "1IJsZ7_L0N2v_Y8zjmyD6KkXDn85VxNis")
DRIVE_API_KEY = os.environ.get("DRIVE_API_KEY", "").strip()

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT_PATH = os.path.join(ROOT, "videos.json")
VERTICAL_PATH = os.path.join(ROOT, "vertical.json")

NS = {
    "a": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
}


def fetch_feed():
    request = urllib.request.Request(
        FEED_URL,
        headers={"User-Agent": "Mozilla/5.0 (portfolio-site feed reader)"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def parse_feed(xml_bytes):
    root = ET.fromstring(xml_bytes)
    videos = []
    for entry in root.findall("a:entry", NS):
        video_id = entry.findtext("yt:videoId", default="", namespaces=NS).strip()
        title = entry.findtext("a:title", default="", namespaces=NS).strip()
        published = entry.findtext("a:published", default="", namespaces=NS).strip()
        link = ""
        for link_el in entry.findall("a:link", NS):
            if link_el.get("rel", "alternate") == "alternate":
                link = link_el.get("href", "")
                break
        if not video_id or not title:
            continue
        videos.append(
            {
                "id": video_id,
                "title": title,
                "published": published,
                "short": "/shorts/" in link,
            }
        )
    videos.sort(key=lambda v: v["published"], reverse=True)
    return videos


def fetch_vertical():
    """Lists the video files inside the public Google Drive folder."""
    query = f"'{DRIVE_FOLDER_ID}' in parents and mimeType contains 'video/' and trashed = false"
    params = urllib.parse.urlencode(
        {
            "q": query,
            "fields": "files(id,name,createdTime,thumbnailLink)",
            "orderBy": "createdTime desc",
            "pageSize": "50",
            "key": DRIVE_API_KEY,
        }
    )
    request = urllib.request.Request(
        f"https://www.googleapis.com/drive/v3/files?{params}",
        headers={"User-Agent": "Mozilla/5.0 (portfolio-site drive reader)"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.loads(response.read().decode("utf-8"))

    videos = []
    for item in data.get("files", []):
        file_id = item.get("id", "")
        title = os.path.splitext(item.get("name", ""))[0].strip() or "Vertical Video"
        if not file_id:
            continue
        videos.append(
            {
                "id": file_id,
                "title": title,
                "published": item.get("createdTime", ""),
                "thumb": (item.get("thumbnailLink", "") or "").replace("=s220", "=s640"),            }
        )
    return videos


def update_vertical():
    """Never stops the build. If anything fails, the old vertical.json stays."""
    if not DRIVE_API_KEY:
        print("DRIVE_API_KEY is not set, skipping the Drive videos.")
        return
    try:
        videos = fetch_vertical()
    except urllib.error.HTTPError as error:
        reason = ""
        try:
            reason = json.loads(error.read().decode("utf-8"))["error"]["message"]
        except Exception:
            pass
        print(f"Could not read the Drive folder: HTTP {error.code}. {reason}", file=sys.stderr)
        return
    except Exception as error:
        print(f"Could not read the Drive folder: {type(error).__name__}: {error}", file=sys.stderr)
        return

    with open(VERTICAL_PATH, "w", encoding="utf-8") as handle:
        json.dump({"videos": videos}, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(f"Wrote {len(videos)} vertical videos to vertical.json")


def main():
    update_vertical()

    try:
        videos = parse_feed(fetch_feed())
    except Exception as error:  # network problem, channel id wrong, feed changed
        print(f"Could not read the YouTube feed: {error}", file=sys.stderr)
        # Keep the existing videos.json so the site still builds.
        sys.exit(0 if os.path.exists(OUT_PATH) else 1)

    with open(OUT_PATH, "w", encoding="utf-8") as handle:
        json.dump({"videos": videos}, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(f"Wrote {len(videos)} videos to videos.json")


if __name__ == "__main__":
    main()
