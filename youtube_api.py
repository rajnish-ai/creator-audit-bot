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


async def fetch_youtube_trending(api_key: str, niche: str = "general", region: str = "IN", max_results: int = 10) -> list[dict] | dict:
    """Niche ke trending/recent popular videos YouTube API se lao."""
    url = "https://www.googleapis.com/youtube/v3/search"
    params = {
        "part": "snippet", "type": "video", "order": "viewCount",
        "q": "" if niche == "general" else niche,
        "regionCode": region, "maxResults": max_results,
        "publishedAfter": "2026-12-19T00:00:00Z", "key": api_key,
    }
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get(url, params=params)
        if r.status_code != 200:
            return {"error": r.json().get("error", {}).get("message", "Unknown error")}
        out = []
        for item in r.json().get("items", []):
            vid = item.get("id", {}).get("videoId")
            if vid:
                out.append({
                    "title": item["snippet"]["title"],
                    "channel": item["snippet"].get("channelTitle", ""),
                    "url": f"https://youtube.com/watch?v={vid}",
                })
        return out
