Social Intelligence Engine — Demo

This demo implements Level 0, Level 1, Level 2, and Level 3 requirements from the Discovered Labs Build Challenge.
It provides comprehensive social intelligence including subreddit discovery, entity resolution, relationship inference, competitive exposure tracking, and cross-channel influence propagation analysis.

Quick start (Linux):

1) Build & run with docker-compose

```bash
cd /home/dell-l-58/Documents/new_task
docker-compose build
docker-compose up
```

2) Open the UI at http://localhost:3000 and enter a domain (e.g. openai.com)

Notes & tradeoffs:
- Data collection: reddit public JSON endpoints, HackerNews Algolia API, and Nitter (Twitter scraper) are used (no API keys required). This is simple but rate-limited and fragile; for production we'd use authenticated APIs with retries and caching.
- Entity resolution: spaCy NER + normalization + fuzzy matching. This works for many aliases but will miss context-specific paraphrases ("the company behind ChatGPT"). To handle those, a hybrid approach (embedding similarity or LLM) would be added.
- Relationship inference: rule-based keywords + entity co-occurrence + optional LLM. Works for clear phrases, but LLMs provide much better precision/recall.
- Cross-channel propagation: Temporal analysis of post timestamps to determine lead/follow relationships between platforms.

What's included:
- backend: FastAPI app with comprehensive endpoints
- frontend: React demo UI with graph visualization
- docker-compose to launch both services
- Multi-platform data collection (Reddit, HackerNews, Twitter)
- Cross-channel influence modeling and prediction

Using Groq (Groq.ai) LLM — .env and docker-compose
-------------------------------------------------
This project supports optional LLM-based relationship extraction using Groq. To enable it:

1) Copy `.env.example` to `.env` and add your Groq credentials (do NOT commit `.env`):

```bash
cp .env.example .env
# edit .env and set GROQ_API_KEY and optionally GROQ_API_URL
```

2) `docker-compose.yml` is configured to load `.env` into the backend container. The backend will enable LLM calls when `GROQ_API_KEY` is present.

API endpoints (Level 0 — Level 3)
--------------------------------
- POST /discover — body {"domain":"openai.com","query":"openai"}
	- discovers and ranks subreddits, fetches top posts, extracts entities and relationships (LLM if GROQ_API_KEY present).
- GET /entities — returns last extracted entities (call /discover first)
- GET /relationships — returns last relationships
- GET /graph — returns graph JSON (nodes & edges) for visualization
- POST /track — body {"target":"openai","competitors":["microsoft","anthropic"]}
	- computes share-of-voice, sentiment summary, co-mentions, and anomaly detection over last fetched posts
- POST /level3/multiplatform — body {"query":"openai","platforms":["reddit","hackernews","twitter"],"limit_per_platform":20}
	- fetches data from multiple platforms concurrently
- POST /level3/propagation — body {"target_entities":["openai","microsoft"]}
	- analyzes cross-channel propagation patterns and builds influence graphs
- GET /level3/influence-graph — returns influence flow graph for visualization
- GET /entities — returns last extracted entities (call /discover first)
- GET /relationships — returns last relationships
- GET /graph — returns graph JSON (nodes & edges) for visualization
- POST /track — body {"target":"openai","competitors":["microsoft","anthropic"]}
	- computes share-of-voice, sentiment summary, co-mentions, and anomaly detection over last fetched posts

Example curl sequence to test up to Level 2
-----------------------------------------

1) Run discover for `openai.com` (this fetches subreddits and posts):

```bash
curl -X POST http://localhost:8000/discover -H "Content-Type: application/json" -d '{"domain":"openai.com"}' | jq .
```

2) Optionally inspect graph or entities:

```bash
curl http://localhost:8000/graph | jq .
curl http://localhost:8000/entities | jq .
```

3) Run tracking for target + competitors (Level 2):

```bash
curl -X POST http://localhost:8000/track -H "Content-Type: application/json" -d '{"target":"openai","competitors":["microsoft","anthropic"]}' | jq .
```

4) Run multi-platform data collection (Level 3):

```bash
curl -X POST http://localhost:8000/level3/multiplatform -H "Content-Type: application/json" -d '{"query":"openai","platforms":["reddit","hackernews","twitter"],"limit_per_platform":20}' | jq .
```

5) Run cross-channel propagation analysis (Level 3):

```bash
curl -X POST http://localhost:8000/level3/propagation -H "Content-Type: application/json" -d '{"target_entities":["openai","microsoft","anthropic"]}' | jq .
```

6) Frontend: open http://localhost:3000 — run Discover then use the Competitive Tracking panel to run `/track` via the UI. For Level 3, use the dedicated Level 3 tabs for multi-platform analysis and propagation modeling.

Notes & troubleshooting
-----------------------
- If you enable Groq and the LLM calls fail, the backend falls back to rule-based extraction.
- The Groq integration in `backend/app/llm.py` assumes a chat completions endpoint and tries to parse returned text as JSON. You may need to adjust `GROQ_API_URL` and the prompt to match your Groq model's expected inputs/outputs.
- For long-running collection and real-time tracking, persistent storage and background jobs are recommended. This demo keeps everything in memory for simplicity.
- Multi-platform scraping uses public APIs and scrapers to avoid costs. Twitter scraping via Nitter may be rate-limited or blocked.
- Cross-channel propagation analysis uses timestamp-based temporal ordering to determine influence flows. More sophisticated models could incorporate content similarity and network analysis.

