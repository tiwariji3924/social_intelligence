from typing import List, Dict, Any, Tuple
from datetime import datetime, timedelta
from collections import defaultdict, Counter
import statistics
import networkx as nx

def analyze_cross_channel_propagation(posts_by_platform: Dict[str, List[Dict[str, Any]]], 
                                     target_entities: List[str]) -> Dict[str, Any]:
    """
    Analyze how discussions propagate between channels.
    
    Args:
        posts_by_platform: Dict with platform names as keys and list of posts as values
        target_entities: List of entity names to track
    
    Returns:
        Dict with propagation analysis results
    """
    # Flatten all posts with platform info
    all_posts = []
    for platform, posts in posts_by_platform.items():
        for post in posts:
            if post.get('created_utc'):
                timestamp = datetime.fromtimestamp(post['created_utc'])
                text = (post.get('title', '') + ' ' + post.get('selftext', '')).lower()
                
                # Check if post mentions any target entities
                mentioned_entities = [entity for entity in target_entities if entity.lower() in text]
                
                if mentioned_entities:
                    all_posts.append({
                        'platform': platform,
                        'timestamp': timestamp,
                        'text': text,
                        'mentioned_entities': mentioned_entities,
                        'id': post.get('id'),
                        'title': post.get('title', ''),
                        'score': post.get('score', 0)
                    })
    
    # Sort posts by timestamp
    all_posts.sort(key=lambda x: x['timestamp'])
    
    # Group by topic/entity mentions within time windows
    time_window_hours = 24  # Consider posts within 24 hours as related
    
    topics = defaultdict(list)
    for post in all_posts:
        # Create topic key from mentioned entities
        topic_key = tuple(sorted(post['mentioned_entities']))
        if topic_key:
            topics[topic_key].append(post)
    
    # Analyze propagation patterns
    propagation_patterns = []
    influence_flow = defaultdict(lambda: defaultdict(int))
    
    for topic, topic_posts in topics.items():
        if len(topic_posts) < 2:
            continue
            
        # Sort by timestamp
        topic_posts.sort(key=lambda x: x['timestamp'])
        
        # Track first appearance per platform
        first_appearance = {}
        platform_sequence = []
        
        for post in topic_posts:
            platform = post['platform']
            if platform not in first_appearance:
                first_appearance[platform] = post['timestamp']
                platform_sequence.append(platform)
        
        # Calculate time differences between platforms
        platform_order = []
        for platform in platform_sequence:
            platform_order.append({
                'platform': platform,
                'first_post_time': first_appearance[platform],
                'post_count': len([p for p in topic_posts if p['platform'] == platform])
            })
        
        # Determine lead/follow relationships
        if len(platform_order) >= 2:
            lead_platform = platform_order[0]['platform']
            time_diffs = []
            
            for i in range(1, len(platform_order)):
                time_diff = (platform_order[i]['first_post_time'] - platform_order[0]['first_post_time']).total_seconds() / 3600
                time_diffs.append(time_diff)
                
                # Record influence flow
                influence_flow[platform_order[0]['platform']][platform_order[i]['platform']] += 1
            
            propagation_patterns.append({
                'topic': list(topic),
                'platform_sequence': [p['platform'] for p in platform_order],
                'time_differences_hours': time_diffs,
                'lead_platform': lead_platform,
                'total_posts': len(topic_posts)
            })
    
    # Build influence graph
    influence_graph = build_influence_graph(influence_flow)
    
    # Predict next platforms
    predictions = predict_next_platforms(influence_flow, posts_by_platform)
    
    return {
        'propagation_patterns': propagation_patterns,
        'influence_flow': dict(influence_flow),
        'influence_graph': influence_graph,
        'predictions': predictions,
        'total_topics_analyzed': len(topics),
        'cross_channel_topics': len([t for t in topics.values() if len(set(p['platform'] for p in t)) > 1])
    }

def build_influence_graph(influence_flow: Dict[str, Dict[str, int]]) -> Dict[str, Any]:
    """Build a graph representation of cross-channel influence."""
    G = nx.DiGraph()
    
    for from_platform, to_platforms in influence_flow.items():
        for to_platform, weight in to_platforms.items():
            G.add_edge(from_platform, to_platform, weight=weight)
    
    # Calculate centrality measures
    try:
        betweenness = nx.betweenness_centrality(G)
        degree = dict(G.degree())
    except:
        betweenness = {}
        degree = {}
    
    nodes = []
    for node in G.nodes():
        nodes.append({
            'id': node,
            'label': node,
            'betweenness_centrality': betweenness.get(node, 0),
            'degree': degree.get(node, 0)
        })
    
    edges = []
    for from_node, to_node, data in G.edges(data=True):
        edges.append({
            'from': from_node,
            'to': to_node,
            'weight': data.get('weight', 1),
            'label': str(data.get('weight', 1))
        })
    
    return {'nodes': nodes, 'edges': edges}

def predict_next_platforms(influence_flow: Dict[str, Dict[str, int]], 
                          current_platform_data: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """Predict which platforms are likely to discuss topics next based on historical patterns."""
    
    # Calculate transition probabilities
    total_transitions = defaultdict(int)
    transition_probs = defaultdict(lambda: defaultdict(float))
    
    for from_platform, to_platforms in influence_flow.items():
        total_from = sum(to_platforms.values())
        total_transitions[from_platform] = total_from
        for to_platform, count in to_platforms.items():
            transition_probs[from_platform][to_platform] = count / total_from if total_from > 0 else 0
    
    # Find platforms that are currently active but haven't been analyzed recently
    recent_activity = {}
    now = datetime.now()
    
    for platform, posts in current_platform_data.items():
        if posts:
            latest_post = max(posts, key=lambda x: x.get('created_utc', 0))
            hours_since_last = (now - datetime.fromtimestamp(latest_post.get('created_utc', 0))).total_seconds() / 3600
            recent_activity[platform] = hours_since_last
    
    predictions = {}
    for from_platform, probs in transition_probs.items():
        if from_platform in recent_activity and recent_activity[from_platform] < 6:  # Active in last 6 hours
            predictions[from_platform] = dict(probs)
    
    return {
        'transition_probabilities': {k: dict(v) for k, v in transition_probs.items()},
        'active_platforms': recent_activity,
        'next_platform_predictions': predictions
    }

def validate_propagation_predictions(historical_patterns: List[Dict[str, Any]], 
                                   actual_events: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Validate prediction accuracy using historical data."""
    # This would compare predicted propagation vs actual
    # For now, return a placeholder
    return {
        'accuracy_score': 0.0,  # Would calculate based on actual vs predicted
        'validation_note': 'Validation requires more historical data collection'
    }