import httpx
import asyncio
from typing import List, Dict, Any
from datetime import datetime, timedelta
import re
from bs4 import BeautifulSoup

HEADERS = {"User-Agent": "social-intel-demo/0.1 (by /u/example)"}

async def discover_subreddits(query: str) -> List[Dict[str, Any]]:
    """
    Discover subreddits related to query using Reddit's public subreddit search endpoint.
    Returns list of subreddit dicts with keys: display_name, display_name_prefixed, subscribers, active_user_count
    """
    url = f"https://www.reddit.com/subreddits/search.json?q={query}"
    async with httpx.AsyncClient(timeout=15.0, headers=HEADERS) as client:
        r = await client.get(url)
        if r.status_code != 200:
            return []
        data = r.json()
        subs = []
        for child in data.get('data', {}).get('children', []):
            d = child.get('data', {})
            subs.append({
                'display_name': d.get('display_name'),
                'display_name_prefixed': d.get('display_name_prefixed'),
                'title': d.get('title'),
                'subscribers': d.get('subscribers', 0) or 0,
                'active_user_count': d.get('accounts_active', 0) or 0
            })
        return subs

async def fetch_subreddit_posts(subreddit: str, limit: int = 50) -> List[Dict[str, Any]]:
    """
    Fetch top posts from subreddit using reddit JSON endpoint.
    """
    url = f"https://www.reddit.com/r/{subreddit}/top.json?t=month&limit={limit}"
    async with httpx.AsyncClient(timeout=20.0, headers=HEADERS) as client:
        r = await client.get(url)
        if r.status_code != 200:
            return []
        data = r.json()
        posts = []
        for child in data.get('data', {}).get('children', []):
            d = child.get('data', {})
            posts.append({
                'id': d.get('id'),
                'title': d.get('title'),
                'selftext': d.get('selftext', ''),
                'score': d.get('score', 0),
                'num_comments': d.get('num_comments', 0),
                'created_utc': d.get('created_utc'),
                'url': d.get('url'),
                'platform': 'reddit',
                'subreddit': subreddit
            })
        return posts

async def fetch_hackernews_posts(query: str, limit: int = 50) -> List[Dict[str, Any]]:
    """
    Fetch posts from HackerNews search API.
    """
    url = f"https://hn.algolia.com/api/v1/search?query={query}&tags=story&hitsPerPage={limit}"
    async with httpx.AsyncClient(timeout=20.0, headers=HEADERS) as client:
        r = await client.get(url)
        if r.status_code != 200:
            return []
        data = r.json()
        posts = []
        for hit in data.get('hits', []):
            posts.append({
                'id': str(hit.get('objectID')),
                'title': hit.get('title', ''),
                'selftext': hit.get('url', ''),  # HN stories often have URLs instead of text
                'score': hit.get('points', 0),
                'num_comments': hit.get('num_comments', 0),
                'created_utc': hit.get('created_at_i'),
                'url': hit.get('url'),
                'platform': 'hackernews',
                'author': hit.get('author')
            })
        return posts

async def fetch_twitter_posts(query: str, limit: int = 50) -> List[Dict[str, Any]]:
    """
    Scrape recent tweets using Nitter (Twitter scraper) instances.
    Note: This is a scraping approach to avoid API costs. May be rate-limited.
    """
    # Use a public Nitter instance (may change)
    base_url = "https://nitter.net"
    search_url = f"{base_url}/search?f=tweets&q={query}&since=&until=&near="
    
    async with httpx.AsyncClient(timeout=20.0, headers=HEADERS) as client:
        try:
            r = await client.get(search_url)
            if r.status_code != 200:
                return []
            
            soup = BeautifulSoup(r.text, 'html.parser')
            tweets = soup.find_all('div', class_='tweet-body')
            
            posts = []
            for i, tweet_body in enumerate(tweets[:limit]):
                # Extract tweet text
                text_div = tweet_body.find('div', class_='tweet-content')
                text = text_div.get_text(strip=True) if text_div else ''
                
                # Extract timestamp
                date_elem = tweet_body.find('span', class_='tweet-date')
                timestamp = None
                if date_elem and date_elem.get('data-timestamp'):
                    timestamp = int(date_elem['data-timestamp'])
                
                posts.append({
                    'id': f"tweet_{i}",
                    'title': text[:200],  # Use title for consistency
                    'selftext': text,
                    'score': 0,  # Twitter doesn't have scores like Reddit
                    'num_comments': 0,
                    'created_utc': timestamp,
                    'url': '',
                    'platform': 'twitter',
                    'author': 'unknown'
                })
            
            return posts
        except Exception as e:
            print(f"Twitter scraping error: {e}")
            return []

async def fetch_multiplatform_posts(query: str, platforms: List[str] = None, limit_per_platform: int = 20) -> Dict[str, List[Dict[str, Any]]]:
    """
    Fetch posts from multiple platforms concurrently.
    platforms: list of ['reddit', 'hackernews', 'twitter']
    """
    if platforms is None:
        platforms = ['reddit', 'hackernews', 'twitter']
    
    tasks = []
    
    if 'reddit' in platforms:
        # For Reddit, we need to discover subreddits first, then fetch from top ones
        subs = await discover_subreddits(query)
        top_subs = [s['display_name'] for s in sorted(subs, key=lambda x: x['subscribers'], reverse=True)[:3]]
        reddit_tasks = [fetch_subreddit_posts(sub, limit_per_platform) for sub in top_subs]
        tasks.extend(reddit_tasks)
    
    if 'hackernews' in platforms:
        tasks.append(fetch_hackernews_posts(query, limit_per_platform))
    
    if 'twitter' in platforms:
        tasks.append(fetch_twitter_posts(query, limit_per_platform))
    
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    # Organize results by platform
    platform_data = {}
    idx = 0
    
    if 'reddit' in platforms:
        reddit_subs = [s['display_name'] for s in sorted(subs, key=lambda x: x['subscribers'], reverse=True)[:3]]
        for sub in reddit_subs:
            platform_data[f'reddit_{sub}'] = results[idx] if not isinstance(results[idx], Exception) else []
            idx += 1
    
    if 'hackernews' in platforms:
        platform_data['hackernews'] = results[idx] if not isinstance(results[idx], Exception) else []
        idx += 1
    
    if 'twitter' in platforms:
        platform_data['twitter'] = results[idx] if not isinstance(results[idx], Exception) else []
        idx += 1
    
    return platform_data

# synchronous wrappers

def discover_subreddits_sync(query: str):
    return asyncio.get_event_loop().run_until_complete(discover_subreddits(query))

def fetch_subreddit_posts_sync(subreddit: str, limit: int = 50):
    return asyncio.get_event_loop().run_until_complete(fetch_subreddit_posts(subreddit, limit))

def fetch_hackernews_posts_sync(query: str, limit: int = 50):
    return asyncio.get_event_loop().run_until_complete(fetch_hackernews_posts(query, limit))

def fetch_twitter_posts_sync(query: str, limit: int = 50):
    return asyncio.get_event_loop().run_until_complete(fetch_twitter_posts(query, limit))

def fetch_multiplatform_posts_sync(query: str, platforms: List[str] = None, limit_per_platform: int = 20):
    return asyncio.get_event_loop().run_until_complete(fetch_multiplatform_posts(query, platforms, limit_per_platform))
