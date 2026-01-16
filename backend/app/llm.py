import os
import requests
from typing import List, Dict, Any, Tuple
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

GROQ_API_KEY = os.getenv('GROQ_API_KEY')
GROQ_API_URL = os.getenv('GROQ_API_URL', 'https://api.groq.com/openai/v1/chat/completions')


def _build_session(retries: int = 3, backoff_factor: float = 0.5) -> requests.Session:
    s = requests.Session()
    retries_cfg = Retry(total=retries, backoff_factor=backoff_factor, status_forcelist=[429, 500, 502, 503, 504], allowed_methods=frozenset(['POST','GET']))
    adapter = HTTPAdapter(max_retries=retries_cfg)
    s.mount('https://', adapter)
    s.mount('http://', adapter)
    return s


def call_groq(messages: List[Dict[str, str]], max_tokens: int = 512, timeout: int = 30) -> Dict[str, Any]:
    """Call the Groq API with chat completions format. Raises RuntimeError if API key missing or network error persists."""
    if not GROQ_API_KEY:
        raise RuntimeError('GROQ_API_KEY not set')
    headers = {
        'Authorization': f'Bearer {GROQ_API_KEY}',
        'Content-Type': 'application/json'
    }
    payload = {
        'model': 'llama3-8b-8192',  # or another available model
        'messages': messages,
        'max_tokens': max_tokens,
        'temperature': 0.1
    }
    sess = _build_session()
    r = sess.post(GROQ_API_URL, json=payload, headers=headers, timeout=timeout)
    r.raise_for_status()
    return r.json()


def _extract_json_list_from_response(resp: Dict[str, Any]) -> List[Dict[str, Any]]:
    parsed: List[Dict[str, Any]] = []
    try:
        # For chat completions, extract from choices[0].message.content
        if isinstance(resp, dict) and 'choices' in resp and len(resp['choices']) > 0:
            content = resp['choices'][0].get('message', {}).get('content', '')
            if isinstance(content, str) and content.strip():
                try:
                    import json
                    candidate = json.loads(content.strip())
                    if isinstance(candidate, list):
                        parsed = candidate
                except Exception:
                    pass
    except Exception:
        parsed = []
    return parsed


def extract_relations_via_llm(text: str) -> Dict[str, Any]:
    """Call Groq and attempt to parse relation triplets.

    Returns a dict: {'parsed': list_of_triplets_or_empty, 'raw': raw_response}
    Raises RuntimeError on unrecoverable errors.
    """
    messages = [
        {"role": "system", "content": "You are an expert at extracting entity relationships from text. Extract all entity relationship triplets from the provided text. Return a JSON array where each item has keys: subject, relation, object. Use short canonical labels when possible. Relations should be from the Google Knowledge Graph schema like: founder, ceo, employee, investor, competitor, parentCompany, subsidiary, partner, acquiredBy, boardMember, advisor, alumniOf, affiliation, or custom ones if needed."},
        {"role": "user", "content": f"Text:\n{text}\n\nReturn only the JSON array:"}
    ]
    try:
        resp = call_groq(messages)
    except Exception as e:
        # propagate error to caller for handling (no fallback here)
        raise RuntimeError(f'LLM provider error: {e}')

    parsed = _extract_json_list_from_response(resp)
    return {'parsed': parsed, 'raw': resp}
