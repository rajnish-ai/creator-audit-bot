import httpx

async def fetch_youtube_metadata(video_id: str, api_key: str) -> dict | None:
    url = "https://www.googleapis.com/youtube/v3/videos"
    params = {"part": "snippet,statistics", "id": video_id, "key": api_key}
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get(url, params=params)
        if r.status_code != 200:
            return {"error": r.json().get("error", {}).get("message", "Unknown error")}
        items = r.json().get("items", [])
        if not items:
            return None
        item = items[0]
        return {
            "title": item["snippet"]["title"],
            "description": item["snippet"].get("description", ""),
            "tags": item["snippet"].get("tags", []),
            "views": item["statistics"].get("viewCount"),
            "likes": item["statistics"].get("likeCount"),
            "comments": item["statistics"].get("commentCount"),
        }
