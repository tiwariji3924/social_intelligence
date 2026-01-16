from typing import List, Dict, Any
import spacy
import os

nlp = spacy.load('en_core_web_sm')

# Very small rule-based relationship extraction using dependency roles and keywords
RELATION_KEYWORDS = {
    'invest': ['invest', 'funded', 'invested', 'backed', 'partnered'],
    'criticize': ['criticize', 'criticized', 'attack', 'slam'],
    'announce': ['announce', 'announced', 'reveal', 'launch'],
    'acquire': ['acquire', 'acquired', 'buy', 'bought', 'acquisition'],
}

# Optionally use LLM (Groq) if API key present
USE_LLM = bool(os.getenv('GROQ_API_KEY'))
if USE_LLM:
    try:
        from .llm import extract_relations_via_llm
    except Exception:
        USE_LLM = False


def extract_relationships(texts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rels = []
    for item in texts:
        txt = (item.get('title','') or '') + '\n' + (item.get('selftext','') or '')
        doc = nlp(txt)
        for sent in doc.sents:
            sent_text = sent.text
            # If LLM available, ask it for relations from the sentence
            if USE_LLM:
                try:
                    llm_rels = extract_relations_via_llm(sent_text)
                    for lr in llm_rels:
                        # expect lr to have subject, relation, object
                        subj = lr.get('subject') or lr.get('s')
                        obj = lr.get('object') or lr.get('o')
                        rel = lr.get('relation') or lr.get('r')
                        if subj and obj and rel:
                            rels.append({'type': rel, 'text': sent_text, 'entities': [subj, obj], 'source': 'llm'})
                except Exception:
                    pass

            # fallback rule-based
            for key, kws in RELATION_KEYWORDS.items():
                for kw in kws:
                    if kw in sent_text.lower():
                        # naive: extract PERSON/ORG around the verb
                        ents = [e.text for e in sent.ents if e.label_ in ('PERSON','ORG')]
                        if len(ents) >= 2:
                            rels.append({'type': key, 'text': sent_text, 'entities': ents, 'source': 'rule'})
                        elif len(ents) == 1:
                            rels.append({'type': key, 'text': sent_text, 'entities': ents, 'source': 'rule'})
                        break
    return rels
