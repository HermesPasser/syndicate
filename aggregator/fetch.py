import requests


def fetch_rss(url: str) -> str:
    # TODO: conditional GET using subscription.etag/last_modified
    response = requests.get(url, timeout=2)
    response.raise_for_status()
    return response.text
