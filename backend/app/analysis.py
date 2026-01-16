from typing import List, Dict, Any
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
from collections import Counter, defaultdict
from datetime import datetime
import statistics

analyzer = SentimentIntensityAnalyzer()

ALIASES = {
    "openai": ["openai", "chatgpt", "gpt", "dall-e", "midjourney"],
    "google": ["google", "deepmind", "bard", "gemini", "android"],
    "microsoft": ["microsoft", "msft", "azure", "bing", "github"],
    "apple": ["apple", "tim cook", "ios", "mac", "iphone", "siri"],
    "amazon": ["amazon", "aws", "jeff bezos", "alexa", "prime"],
    "meta": ["meta", "facebook", "instagram", "whatsapp", "oculus"],
    "tesla": ["tesla", "elon musk", "spacex", "neuralink"],
    "nvidia": ["nvidia", "nvda", "geforce"],
    "amd": ["amd", "ryzen"],
    "intel": ["intel", "xeon"],
}


def analyze_sentiment(texts: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute sentiment scores for each post and return aggregated distribution."""
    scores = []
    for t in texts:
        txt = (t.get('title','') or '') + '\n' + (t.get('selftext','') or '')
        s = analyzer.polarity_scores(txt)
        scores.append({'compound': s['compound'], 'neg': s['neg'], 'neu': s['neu'], 'pos': s['pos'], 'subreddit': t.get('subreddit')})
    # bucket compound into positive/neutral/negative
    buckets = Counter()
    per_sub = defaultdict(list)
    for s in scores:
        c = s['compound']
        if c >= 0.05:
            buckets['positive'] += 1
        elif c <= -0.05:
            buckets['negative'] += 1
        else:
            buckets['neutral'] += 1
        per_sub[s['subreddit']].append(c)

    per_sub_summary = {sub: {'count': len(vals), 'avg_compound': (statistics.mean(vals) if vals else 0.0)} for sub, vals in per_sub.items()}

    return {'total': len(scores), 'buckets': dict(buckets), 'per_subreddit': per_sub_summary, 'per_post': scores}


def share_of_voice(texts: List[Dict[str, Any]], target: str, competitors: List[str]) -> Dict[str, Any]:
    """Compute share of voice among target and competitors across texts (simple mention counts)."""
    counts = Counter()
    total_mentions = 0
    all_names = [target.lower()] + [c.lower() for c in (competitors or [])]
    name_to_terms = {}
    for name in all_names:
        terms = ALIASES.get(name, [name])
        name_to_terms[name] = [t.lower() for t in terms]

    for t in texts:
        txt = (
            (t.get('subreddit', '') or '') + ' ' +
            (t.get('title', '') or '') + ' ' +
            (t.get('selftext', '') or '')
        ).lower()

        for name, terms in name_to_terms.items():
            if any(term in txt for term in terms):

                counts[name] += 1
                total_mentions += 1
    sov = {k: {'count': counts.get(k,0), 'share': (counts.get(k,0)/total_mentions if total_mentions>0 else 0.0)} for k in all_names}

    return {'total_mentions': total_mentions, 'share_of_voice': sov}


def co_mentions(texts: List[Dict[str, Any]], names: List[str]) -> Dict[str, Any]:
    """Compute co-mention counts for provided names."""
    names = [n.lower() for n in names]
    name_to_terms = {}
    for name in names:
        terms = ALIASES.get(name, [name])
        name_to_terms[name] = [t.lower() for t in terms]
    pairs = Counter()
    for t in texts:
        txt = ((t.get('title','') or '') + ' ' + (t.get('selftext','') or '')).lower()
        present = []
        for name, terms in name_to_terms.items():
            if any(term in txt for term in terms):
                present.append(name)
        for i in range(len(present)):
            for j in range(i+1, len(present)):
                pairs[(present[i], present[j])] += 1
    return {'co_mentions': [{ 'pair': p, 'count': c } for p,c in pairs.items()]}


def detect_anomalies(history: List[Dict[str, Any]], current_count: int, threshold_z: float = 3.0) -> Dict[str, Any]:
    """Given historical counts (list of ints under 'count'), detect if current_count is anomalous using z-score."""
    counts = []
    for h in (history or []):
        try:
            counts.append(h.get('count', 0))
        except (ValueError, TypeError):
            counts.append(0.0)
    print("Historical counts for anomaly detection:", counts, "len:", len(counts))
    if len(counts) < 2:
        return {'is_anomaly': False, 'reason': 'insufficient_history'}
    try:
        mean = statistics.mean(counts)
        stdev = statistics.stdev(counts)
        print("Anomaly detection - mean:", mean, "stdev:", stdev, "current_count:", current_count)
        if stdev == 0:
            is_anomaly = current_count != mean  # If all historical are same, anomaly if current differs
            return {'is_anomaly': is_anomaly, 'z_score': 0.0, 'mean': mean, 'stdev': stdev}
        z = (current_count - mean) / stdev
        return {'is_anomaly': abs(z) >= threshold_z, 'z_score': z, 'mean': mean, 'stdev': stdev}
    except Exception as e:
        print("Error in anomaly detection:", e)
        return {'is_anomaly': False, 'reason': f'calculation_error: {str(e)}'}

