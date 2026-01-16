from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import logging
import asyncio
from pydantic import BaseModel
from typing import List, Dict, Any
from datetime import datetime
from app.scraper import discover_subreddits, fetch_subreddit_posts, fetch_multiplatform_posts
from app.entity import extract_entities_and_resolve
from app.relationship import extract_relationships
from app.graph import build_graph_json
from app.analysis import analyze_sentiment, share_of_voice, co_mentions, detect_anomalies
from app.propagation import analyze_cross_channel_propagation
from fastapi import Body
from pydantic import BaseModel
from typing import Optional

app = FastAPI(title="Social Intelligence Engine (Demo)")

logging.basicConfig(level=logging.INFO)


# Allow local frontend to call
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class DiscoverRequest(BaseModel):
    domain: str
    query: str = None

# Simple in-memory store for demo (replace with DB for production)
STORE: Dict[str, Any] = {
    'last_discover': None,
    'entities': None,
    'relationships': None,
    'level3_jobs': {},  # job_id -> {status, created, updated, result/error}
}


@app.post("/discover")
async def discover(req: DiscoverRequest):
    domain = req.domain
    query = req.query or domain.split(".")[0]
    logging.info(f"/discover called for domain={domain} query={query}")
    # Discover candidate subreddits
    subs = await discover_subreddits(query)
    logging.info(f"discover_subreddits returned {len(subs)} candidates")
    if not subs:
        raise HTTPException(status_code=404, detail="No subreddits found")

    # Rank and compute business value scores (simple heuristic)
    ranked = []
    for s in subs:
        # business value score: weighted sum of activity, subscribers, relevance
        score = s.get('subscribers', 0) * 0.00001 + s.get('active_user_count', 0) * 0.001 + (1.0 if query.lower() in s.get('display_name_prefixed','').lower() else 0.0)
        ranked.append({**s, 'business_value': round(score, 4)})
    ranked = sorted(ranked, key=lambda x: x['business_value'], reverse=True)[:20]

    # Fetch posts from top 5 for demo (parallelized)
    top5 = [r['display_name'] for r in ranked[:5]]
    posts = {}
    # run fetches concurrently to reduce overall latency
    fetch_tasks = [fetch_subreddit_posts(name, limit=20) for name in top5]
    try:
        results = await asyncio.gather(*fetch_tasks)
    except Exception as e:
        logging.warning(f"Error during concurrent fetch_subreddit_posts: {e}")
        results = []
    for name, res in zip(top5, results):
        posts[name] = res or []
    logging.info(f"Fetched posts for top5 subs: {list(posts.keys())}")

    # Extract entities from fetched posts (simple)
    texts = []
    posts_flat = []
    for name, p in posts.items():
        for item in p:
            texts.append({'subreddit': name, 'title': item.get('title',''), 'selftext': item.get('selftext','')})
            posts_flat.append({'id': item.get('id'), 'title': item.get('title',''), 'selftext': item.get('selftext',''), 'subreddit': name})

    entities = extract_entities_and_resolve(texts)

    # Extract relationships
    relationships = extract_relationships(texts)

    result = {
        'query': query,
        'ranked_subreddits': ranked,
        'top5_posts_sample': {k: v[:5] for k,v in posts.items()},
        'entities': entities,
        'relationships_sample': relationships[:50]
    }

    # persist to in-memory store for demo
    STORE['last_discover'] = result
    STORE['entities'] = entities
    STORE['relationships'] = relationships
    # build graph JSON and store it for the frontend
    try:
        # pass flattened posts so nodes can include sample posts mentioning the entity
        STORE['graph'] = build_graph_json(entities, relationships, posts_flat)
    except Exception:
        STORE['graph'] = {'nodes': [], 'edges': []}

    return result


@app.get("/entities")
async def get_entities():
    if STORE['entities'] is None:
        return {"status":"no_entities", "detail":"Call /discover first"}
    return STORE['entities']


@app.get("/relationships")
async def get_relationships():
    if STORE['relationships'] is None:
        return {"status":"no_relationships", "detail":"Call /discover first"}
    return {"relationships": STORE['relationships']}


@app.get("/graph")
async def get_graph():
    if STORE.get('graph') is None:
        return {"status":"no_graph", "detail":"Call /discover first"}
    return STORE.get('graph')


@app.get('/entity/{name}')
async def get_entity(name: str):
    # Return node and connected edges for a given canonical entity name
    g = STORE.get('graph')
    if not g:
        return {"status":"no_graph", "detail":"Call /discover first"}
    nodes = [n for n in g.get('nodes', []) if n.get('id') == name or n.get('label', '').lower() == name.lower()]
    edges = [e for e in g.get('edges', []) if e.get('from') == name or e.get('to') == name]
    return {'nodes': nodes, 'edges': edges}


class TrackRequest(BaseModel):
    target: str
    competitors: List[str] = []


@app.post('/track')
async def track(req: TrackRequest):
    """Track target + competitors across last discovered posts and compute share-of-voice, sentiment, co-mentions and anomalies.
    For demo, this runs on posts fetched in the last /discover call and stores a simple timeseries in STORE['timeseries'].
    """
    target = req.target
    competitors = req.competitors or []

    last = STORE.get('last_discover')
    if not last:
        # run a discover automatically
        raise HTTPException(status_code=400, detail='Call /discover first or include posts')

    # flatten posts
    posts = []
    for sub, items in (last.get('top5_posts_sample') or {}).items():
        for p in items:
            posts.append({'subreddit': sub, 'title': p.get('title',''), 'selftext': p.get('selftext','')})

    sov = share_of_voice(posts, target, competitors)
    sentiment = analyze_sentiment(posts)
    cm = co_mentions(posts, [target] + competitors)

    # maintain a simple timeseries per entity in STORE
    ts = STORE.setdefault('timeseries', {})
    now = datetime.utcnow().isoformat()
    for name, info in sov['share_of_voice'].items():
        hist = ts.setdefault(name, [])
        hist.append({'ts': now, 'count': info['count']})
        # keep history length reasonable
        if len(hist) > 100:
            hist.pop(0)

    # detect anomalies for the target
    history = ts.get(target.lower(), [])
    print("History for anomaly detection:", history)
    anomalies = detect_anomalies(history, sov['share_of_voice'].get(target.lower(), {}).get('count', 0))

    return {'share_of_voice': sov, 'sentiment': sentiment, 'co_mentions': cm, 'anomalies': anomalies}


class LLMRequest(BaseModel):
    text: str


class Level3JobRequest(BaseModel):
    text: str
    debug: Optional[bool] = False


async def _run_level3_job(job_id: str, text: str, debug: bool):
    # background runner for Level 3 jobs
    STORE['level3_jobs'][job_id]['status'] = 'running'
    STORE['level3_jobs'][job_id]['updated'] = datetime.utcnow().isoformat()
    try:
        # call blocking LLM code in thread
        from .llm import extract_relations_via_llm
        res = await asyncio.to_thread(extract_relations_via_llm, text)
        parsed = res.get('parsed', []) if isinstance(res, dict) else []
        raw = res.get('raw') if isinstance(res, dict) else None
        # basic validation: ensure parsed is list of objects with required keys
        valid = []
        for item in parsed:
            if isinstance(item, dict) and any(k in item for k in ('subject','relation','object')):
                valid.append(item)
        STORE['level3_jobs'][job_id]['status'] = 'completed'
        STORE['level3_jobs'][job_id]['result'] = {'relations': valid, 'raw': raw if debug else None}
    except Exception as e:
        STORE['level3_jobs'][job_id]['status'] = 'failed'
        STORE['level3_jobs'][job_id]['error'] = str(e)
    finally:
        STORE['level3_jobs'][job_id]['updated'] = datetime.utcnow().isoformat()


@app.post('/level3/jobs')
async def create_level3_job(body: Level3JobRequest):
    """Create an asynchronous Level 3 job. Returns job id which can be polled via GET /level3/jobs/{id}"""
    text = body.text or ''
    if not text:
        raise HTTPException(status_code=400, detail='text is required')
    import uuid
    job_id = str(uuid.uuid4())
    STORE['level3_jobs'][job_id] = {'status': 'pending', 'created': datetime.utcnow().isoformat(), 'updated': datetime.utcnow().isoformat(), 'result': None}
    # schedule background task
    asyncio.create_task(_run_level3_job(job_id, text, bool(body.debug)))
    return {'job_id': job_id, 'status': 'pending'}


@app.post('/level3/mock_create')
async def create_mock_level3_job():
    """Temporary helper for local UI testing: create an immediately-completed Level 3 job with canned results.
    Remove this endpoint before production use.
    """
    import uuid
    job_id = str(uuid.uuid4())
    STORE['level3_jobs'][job_id] = {
        'status': 'completed',
        'created': datetime.utcnow().isoformat(),
        'updated': datetime.utcnow().isoformat(),
        'result': {
            'relations': [
                {'subject': 'OpenAI', 'relation': 'mentions', 'object': 'ChatGPT', 'confidence': 0.95},
                {'subject': 'Anthropic', 'relation': 'competes_with', 'object': 'OpenAI', 'confidence': 0.82}
            ],
            'raw': {'mock': True, 'note': 'This is a canned response for UI testing.'}
        }
    }
    return {'job_id': job_id, 'status': 'completed'}


@app.get('/level3/jobs/{job_id}')
async def get_level3_job(job_id: str):
    job = STORE.get('level3_jobs', {}).get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail='job not found')
    return job


class MultiPlatformRequest(BaseModel):
    query: str
    platforms: List[str] = ['reddit', 'hackernews', 'twitter']
    limit_per_platform: int = 20


@app.post('/level3/multiplatform')
async def fetch_multiplatform_data(req: MultiPlatformRequest):
    """Fetch data from multiple platforms for cross-channel analysis."""
    platforms = req.platforms or ['reddit', 'hackernews', 'twitter']
    logging.info(f"Fetching multiplatform data for query={req.query} platforms={platforms}")
    
    try:
        posts_data = await fetch_multiplatform_posts(req.query, platforms, req.limit_per_platform)
        
        # Store in memory for analysis
        STORE['multiplatform_data'] = posts_data
        
        # Flatten for entity/relationship extraction
        all_posts = []
        for platform_key, posts in posts_data.items():
            for post in posts:
                all_posts.append({
                    'platform': platform_key,
                    'title': post.get('title', ''),
                    'selftext': post.get('selftext', ''),
                    'created_utc': post.get('created_utc')
                })
        
        # Extract entities and relationships
        entities = extract_entities_and_resolve(all_posts)
        relationships = extract_relationships(all_posts)
        
        result = {
            'query': req.query,
            'platforms': platforms,
            'posts_data': posts_data,
            'entities': entities,
            'relationships': relationships,
            'total_posts': sum(len(posts) for posts in posts_data.values())
        }
        
        STORE['multiplatform_result'] = result
        return result
        
    except Exception as e:
        logging.error(f"Multiplatform fetch error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get('/level3/multiplatform')
async def get_multiplatform_data():
    """Get the last multiplatform data fetch."""
    if 'multiplatform_result' not in STORE:
        return {"status": "no_data", "detail": "Call /level3/multiplatform first"}
    return STORE['multiplatform_result']


class PropagationAnalysisRequest(BaseModel):
    target_entities: List[str]


@app.post('/level3/propagation')
async def analyze_propagation(req: PropagationAnalysisRequest):
    """Analyze cross-channel propagation patterns."""
    if 'multiplatform_data' not in STORE:
        raise HTTPException(status_code=400, detail='Call /level3/multiplatform first')
    
    posts_data = STORE['multiplatform_data']
    target_entities = req.target_entities or []
    
    if not target_entities:
        # Try to infer from stored entities
        entities_data = STORE.get('multiplatform_result', {}).get('entities', {})
        entities_list = entities_data.get('entities', [])[:10]  # Top 10 entities
        target_entities = [e['canonical'] for e in entities_list]
    
    logging.info(f"Analyzing propagation for entities: {target_entities}")
    
    try:
        analysis = analyze_cross_channel_propagation(posts_data, target_entities)
        STORE['propagation_analysis'] = analysis
        return analysis
    except Exception as e:
        logging.error(f"Propagation analysis error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get('/level3/propagation')
async def get_propagation_analysis():
    """Get the last propagation analysis."""
    if 'propagation_analysis' not in STORE:
        return {"status": "no_analysis", "detail": "Call /level3/propagation first"}
    return STORE['propagation_analysis']


@app.get('/level3/influence-graph')
async def get_influence_graph():
    """Get the influence flow graph for visualization."""
    analysis = STORE.get('propagation_analysis')
    if not analysis:
        return {"status": "no_analysis", "detail": "Call /level3/propagation first"}
    
    return analysis.get('influence_graph', {'nodes': [], 'edges': []})


@app.post('/llm_extract')
async def llm_extract(body: LLMRequest = Body(...), debug: Optional[bool] = False):
    """Run the Groq LLM extractor on provided text. Body should be {"text": "..."}.
    If debug=true, return raw LLM response in the `raw` key to aid debugging.
    """
    t = body.text or ''
    if not t:
        raise HTTPException(status_code=400, detail='text field is required')
    try:
        from .llm import extract_relations_via_llm
        res = extract_relations_via_llm(t)
        parsed = res.get('parsed', []) if isinstance(res, dict) else []
        raw = res.get('raw') if isinstance(res, dict) else None
        out = {'relations': parsed}
        if debug:
            out['raw'] = raw
        return out
    except RuntimeError as re:
        return {'relations': [], 'error': str(re)}
    except Exception as e:
        return {'relations': [], 'error': str(e)}
