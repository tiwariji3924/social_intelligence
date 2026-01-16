from typing import List, Dict, Any
import spacy
from rapidfuzz import fuzz
import re

nlp = spacy.load('en_core_web_sm')

HANDLE_RE = re.compile(r"@([A-Za-z0-9_]+)")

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

alias_to_canonical = {}
for canon, aliases in ALIASES.items():
    for alias in aliases:
        alias_to_canonical[alias.lower()] = canon.lower()

def normalize_mention(text: str) -> str:
    if not text:
        return ""
    t = text.strip().lower()
    # remove handles
    t = HANDLE_RE.sub(lambda m: m.group(1), t)
    # remove punctuation
    t = re.sub(r"[^a-z0-9\s]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    # resolve aliases
    t = alias_to_canonical.get(t, t)
    return t


def extract_entities_and_resolve(texts: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Extract named entities from a list of texts (each with 'title' and 'selftext')
    and perform simple entity resolution (alias grouping) with confidence scores.

    Returns a dict of canonical_entity -> {aliases: [...], mentions: [{text, subreddit, score}]}
    """
    mentions = []
    for item in texts:
        txt = (item.get('title','') or '') + "\n" + (item.get('selftext','') or '')
        doc = nlp(txt)
        for ent in doc.ents:
            # focus on ORG and PERSON and GPE for now
            if ent.label_ in ('ORG', 'PERSON', 'GPE', 'NORP', 'PRODUCT'):
                raw = ent.text
                norm = normalize_mention(raw)
                mentions.append({'raw': raw, 'norm': norm, 'label': ent.label_, 'subreddit': item.get('subreddit',''), 'context': txt[:300]})

    # Group by fuzzy matching of norm
    canonical = {}
    for m in mentions:
        assigned = False
        for canon, data in canonical.items():
            # compute similarity between norm and canon
            score = fuzz.token_set_ratio(m['norm'], canon)
            if score >= 85:
                # add as alias
                data['aliases'].add(m['raw'])
                data['mentions'].append({**m, 'confidence': score/100.0})
                assigned = True
                break
        if not assigned:
            canonical[m['norm']] = {'aliases': set([m['raw']]), 'mentions': [{**m, 'confidence': 1.0}], 'canonical': m['norm']}

    # prepare output, convert sets to lists and compute aggregate confidence
    out = []
    for canon, data in canonical.items():
        mentions = data['mentions']
        avg_conf = sum([m.get('confidence',1.0) for m in mentions]) / len(mentions)
        out.append({'canonical': canon, 'aliases': list(data['aliases']), 'mentions': mentions, 'avg_confidence': round(avg_conf,3)})

    # sort by mention count
    out = sorted(out, key=lambda x: len(x['mentions']), reverse=True)
    return {'entities': out}
