from typing import Dict, Any, List
import networkx as nx
from networkx.algorithms import community as nx_community

# Map our simple relation keys to Google KG-like relation types
KG_MAP = {
    'invest': 'investor',
    'criticize': 'opponent',
    'announce': 'announcedBy',
    'acquire': 'acquiredBy',
}


def build_graph_json(entities: Dict[str, Any], relationships: List[Dict[str, Any]], posts: List[Dict[str,Any]] = None):
    """
    Build a NetworkX graph from entities and relationships and return a JSON-serializable
    dict with nodes and edges suitable for frontend visualization.

    entities: expected dict with key 'entities' -> list of entity dicts
    relationships: list of relation dicts produced by relationship.extract_relationships
    """
    G = nx.DiGraph()

    # Add entity nodes
    ent_list = entities.get('entities', []) if entities else []
    for e in ent_list:
        node_id = e.get('canonical')
        G.add_node(node_id, label=e.get('canonical'), aliases=e.get('aliases', []), mentions=len(e.get('mentions', [])), avg_conf=e.get('avg_confidence', 0.0))

    # Add edges from relationships
    for r in relationships or []:
        ents = r.get('entities', [])
        rtype = r.get('type')
        kg_type = KG_MAP.get(rtype, rtype)
        # If two entities, create edge from first -> second
        if len(ents) >= 2:
            a = ents[0]
            b = ents[1]
            if not G.has_node(a):
                G.add_node(a, label=a)
            if not G.has_node(b):
                G.add_node(b, label=b)
            # increment weight if edge exists
            if G.has_edge(a, b):
                G[a][b]['weight'] += 1
                G[a][b]['types'].append(kg_type)
            else:
                G.add_edge(a, b, weight=1, types=[kg_type], sample=[r.get('text','')])
        elif len(ents) == 1:
            # single-entity relationships attach to a hub node
            a = ents[0]
            hub = r.get('type') + '_context'
            if not G.has_node(a):
                G.add_node(a, label=a)
            if not G.has_node(hub):
                G.add_node(hub, label=hub)
            if G.has_edge(a, hub):
                G[a][hub]['weight'] += 1
                G[a][hub]['types'].append(kg_type)
            else:
                G.add_edge(a, hub, weight=1, types=[kg_type], sample=[r.get('text','')])

    # Export to node/edge lists
    posts = posts or []
    # simple helper to find sample posts that mention a given token
    def sample_posts_for(token, max_samples=3):
        token_l = (token or '').lower()
        out = []
        for p in posts:
            txt = ((p.get('title','') or '') + '\n' + (p.get('selftext','') or '')).lower()
            if token_l and token_l in txt:
                out.append({'id': p.get('id'), 'title': p.get('title'), 'subreddit': p.get('subreddit'), 'snippet': (txt[:180] + '...') if len(txt) > 180 else txt})
            if len(out) >= max_samples:
                break
        return out

    # compute simple communities (modularity) on undirected version for grouping
    communities = []
    try:
        und = G.to_undirected()
        comms = list(nx_community.greedy_modularity_communities(und)) if und.number_of_nodes() > 0 else []
        for idx, c in enumerate(comms):
            for node in c:
                # store community id on the node attribute
                if node in G.nodes:
                    G.nodes[node]['community'] = idx
        communities = comms
    except Exception:
        communities = []

    nodes = []
    for n, data in G.nodes(data=True):
        nodes.append({
            'id': n,
            'label': data.get('label', str(n)),
            'aliases': data.get('aliases', []),
            'mentions': data.get('mentions', 0),
            'avg_conf': data.get('avg_conf', 0.0),
            'community': data.get('community', None),
            'posts': sample_posts_for(data.get('label') or n, max_samples=3)
        })

    edges = []
    for a, b, data in G.edges(data=True):
        edges.append({'from': a, 'to': b, 'weight': data.get('weight', 1), 'types': data.get('types', []), 'sample': data.get('sample', [])})

    return {'nodes': nodes, 'edges': edges}
