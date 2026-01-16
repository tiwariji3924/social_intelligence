import React, {useState, useEffect, useRef} from 'react';
import './App.css';
import axios from 'axios';
import { DataSet, Network } from 'vis-network/standalone/esm/vis-network';
// charts
import { Bar, Doughnut, Line } from 'react-chartjs-2';
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  BarElement,
  ArcElement,
  PointElement,
  LineElement,
  Tooltip,
  Legend
} from 'chart.js';

ChartJS.register(CategoryScale, LinearScale, BarElement, ArcElement, PointElement, LineElement, Tooltip, Legend);

function App(){
  const [domain, setDomain] = useState('openai.com');
  const [currentLevel, setCurrentLevel] = useState('level1');
  const [level1Done, setLevel1Done] = useState(false);
  const [level2Done, setLevel2Done] = useState(false);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [trackLoading, setTrackLoading] = useState(false);
  const [trackResult, setTrackResult] = useState(null);
  const [target, setTarget] = useState('openai');
  const [competitors, setCompetitors] = useState('microsoft,anthropic');

  const submit = async () => {
    setLoading(true);
    try{
      const r = await axios.post('http://localhost:8000/discover', {domain, query: domain.split('.')[0]});
      console.log('discover result', r.data);
      setResult(r.data);
      // mark level1 complete and advance to level2
      setLevel1Done(true);
      // NOTE: do NOT auto-advance to level2. User should click Level 2 button to view tracking.
    }catch(e){
      alert('Error: ' + (e.response?.data?.detail || e.message));
    }
    setLoading(false);
  }

  const runTrack = async () => {
    setTrackLoading(true);
    setTrackResult(null);
    try{
      const compList = competitors.split(',').map(s=>s.trim()).filter(Boolean);
      const r = await axios.post('http://localhost:8000/track', {target, competitors: compList});
      console.log('track result', r.data);
      setTrackResult(r.data);
      // mark level2 as completed so level3 becomes available
      setLevel2Done(true);
    }catch(e){
      alert('Track error: ' + (e.response?.data?.detail || e.message));
    }
    setTrackLoading(false);
  }

  // Level 3 (LLM-driven insights)
  const [level3Loading, setLevel3Loading] = useState(false);
  const [level3Result, setLevel3Result] = useState(null);
  const [level3JobId, setLevel3JobId] = useState(null);
  const [level3JobStatus, setLevel3JobStatus] = useState(null);

  // Level 3 Multi-platform
  const [multiPlatformLoading, setMultiPlatformLoading] = useState(false);
  const [multiPlatformResult, setMultiPlatformResult] = useState(null);
  const [selectedPlatforms, setSelectedPlatforms] = useState(['reddit', 'hackernews', 'twitter']);
  const [targetEntities, setTargetEntities] = useState('');

  // Level 3 Propagation
  const [propagationLoading, setPropagationLoading] = useState(false);
  const [propagationResult, setPropagationResult] = useState(null);

  const runLevel3 = async (debug=false) => {
    if(!result){ alert('Run Discover first'); return; }
    setLevel3Loading(true);
    setLevel3Result(null);
    setLevel3JobId(null);
    setLevel3JobStatus('creating');
    try{
      // aggregate top posts into a single text blob
      const posts = [];
      for(const [sub, arr] of Object.entries(result.top5_posts_sample || {})){
        for(const p of arr){
          posts.push(`${p.title || ''}\n${p.selftext || ''}\n[subreddit: ${sub}]\n`);
        }
      }
      const text = posts.join('\n---\n').slice(0, 25000); // keep reasonably sized payload

      // create job
      const createResp = await axios.post('http://localhost:8000/level3/jobs', {text, debug});
      const job = createResp.data;
      const jobId = job.job_id || job.id;
      setLevel3JobId(jobId);
      setLevel3JobStatus(job.status || 'created');

      // poll for completion
      const pollInterval = 1500;
      const maxAttempts = 120; // ~3 minutes max
      let attempts = 0;
      while(attempts < maxAttempts){
        await new Promise(r=>setTimeout(r, pollInterval));
        attempts += 1;
        try{
          const poll = await axios.get(`http://localhost:8000/level3/jobs/${jobId}`);
          const data = poll.data;
          setLevel3JobStatus(data.status || 'pending');
          if(data.status === 'completed'){
            setLevel3Result(data.result || {relations:[]});
            setLevel3JobStatus('completed');
            break;
          }
          if(data.status === 'failed'){
            setLevel3JobStatus('failed');
            alert('Level 3 job failed: ' + (data.error || 'unknown'));
            break;
          }
          // otherwise continue polling
        }catch(pollErr){
          console.warn('poll error', pollErr);
          // continue and let retries happen
        }
      }
      if(attempts >= maxAttempts){
        setLevel3JobStatus('timeout');
        alert('Level 3 job timed out.');
      }
    }catch(e){
      console.error('Level 3 error', e);
      alert('Level 3 error: ' + (e.response?.data?.detail || e.message || JSON.stringify(e)));
      setLevel3JobStatus('failed');
    }
    setLevel3Loading(false);
  }

  // Level 3 Multi-platform data collection
  const runMultiPlatform = async () => {
    if(!result){ alert('Run Discover first'); return; }
    setMultiPlatformLoading(true);
    setMultiPlatformResult(null);
    try{
      const query = domain.split('.')[0]; // Use domain prefix as query
      const r = await axios.post('http://localhost:8000/level3/multiplatform', {
        query,
        platforms: selectedPlatforms,
        limit_per_platform: 20
      });
      setMultiPlatformResult(r.data);
    }catch(e){
      alert('Multi-platform fetch error: ' + (e.response?.data?.detail || e.message));
    }
    setMultiPlatformLoading(false);
  }

  // Level 3 Propagation analysis
  const runPropagationAnalysis = async () => {
    if(!multiPlatformResult){ alert('Run Multi-platform fetch first'); return; }
    setPropagationLoading(true);
    setPropagationResult(null);
    try{
      const entities = targetEntities ? targetEntities.split(',').map(s=>s.trim()) : [];
      const r = await axios.post('http://localhost:8000/level3/propagation', {
        target_entities: entities
      });
      setPropagationResult(r.data);
    }catch(e){
      alert('Propagation analysis error: ' + (e.response?.data?.detail || e.message));
    }
    setPropagationLoading(false);
  }

  // Graph rendering
  const graphRef = useRef(null);
  const nodesRef = useRef(null);
  const edgesRef = useRef(null);
  const [selectedNode, setSelectedNode] = useState(null);
  const [clustered, setClustered] = useState(false);
  const [layoutMode, setLayoutMode] = useState('force'); // 'force' or 'hierarchical'
  useEffect(()=>{
    if(!result) return;
    (async ()=>{
      try{
        const r = await axios.get('http://localhost:8000/graph');
        // build nodes/edges with nicer visuals
        // color by detected community if available, else by mentions
        const palette = ['#7c3aed','#06b6d4','#f97316','#ef4444','#f59e0b','#00bcd4','#a78bfa','#10b981'];
        const nodes = new DataSet(r.data.nodes.map(n=>{
          // use mentions or weight heuristics for sizing
          const mentions = n.mentions_count || (n.meta && n.meta.mentions) || (n.mentions && n.mentions.length) || n.value || 1;
          const size = Math.max(8, Math.min(48, 8 + mentions * 2));
          // if backend provided community id, map to palette
          const community = (n.community !== undefined && n.community !== null) ? n.community : null;
          const color = community !== null ? palette[community % palette.length] : (mentions > 5 ? '#7c3aed' : (mentions > 2 ? '#06b6d4' : '#93c5fd'));
          // show label for all nodes (user requested clearer node names)
          const displayLabel = n.label || '';
          const title = `${n.label} ${(n.aliases||[]).slice(0,5).join(', ')}`;
          return {id:n.id, label: displayLabel, title: title, value: mentions, size, color, posts: n.posts || [], community};
        }));
        const edges = new DataSet(r.data.edges.map(e=>({from:e.from, to:e.to, value: Math.max(1, e.weight||1), title: (e.types||[]).join(', ')})));
        // choose container based on current active level so Level1 and Level2 graphs don't conflict
        const containerId = currentLevel === 'level2' ? 'graph-l2' : 'graph-l1';
        const container = document.getElementById(containerId);
        if(!container){
          console.warn('Graph container not found for', containerId);
          return;
        }
        // clear other graph containers to avoid ghost renders
        ['graph-l1','graph-l2'].forEach(id=>{ const el = document.getElementById(id); if(el && el !== container) el.innerHTML = ''; });
        const data = {nodes, edges};
        const options = {
          physics: {stabilization: true, barnesHut: {gravitationalConstant: -2000}},
          nodes: {shape: 'dot', scaling: {min:8, max:48}, font: {size:14, color:'#e6eef8'}},
          edges: {color: 'rgba(255,255,255,0.08)', scaling: {min:1, max:6}, smooth: true},
          interaction: {hover:true, tooltipDelay: 100}
        };
        // destroy existing network if present
        if(graphRef.current){
          try{ graphRef.current.destroy(); }catch(e){}
        }
        graphRef.current = new Network(container, data, options);
        // set layout options based on selected mode
        if(layoutMode === 'hierarchical'){
          try{ graphRef.current.setOptions({layout:{hierarchical:{enabled:true,levelSeparation:140,nodeSpacing:120,direction:'LR',sortMethod:'directed'}}, physics:{enabled:false}}); }catch(e){console.warn('apply hierarchical',e)}
        } else {
          try{ graphRef.current.setOptions({layout:{hierarchical:{enabled:false}}, physics:{barnesHut:{gravitationalConstant:-2000}, stabilization:{iterations:200}}}); }catch(e){console.warn('apply force',e)}
        }
        // keep datasets for event handlers
        nodesRef.current = nodes;
        edgesRef.current = edges;

        // network interactions
        graphRef.current.on('click', params => {
          if(params.nodes && params.nodes.length){
            const nodeId = params.nodes[0];
            const node = nodesRef.current.get(nodeId);
            setSelectedNode(node);
            try{ graphRef.current.selectNodes([nodeId]); graphRef.current.focus(nodeId, {scale:1.4}); }catch(e){}
          } else {
            // clicked on canvas
          }
        });

        graphRef.current.once('stabilizationIterationsDone', ()=>{
          try{ graphRef.current.setOptions({physics:{enabled:false}}); graphRef.current.fit(); }catch(e){}
        });
      }catch(e){
        console.error('graph load error', e);
      }
    })();
    // cleanup on effect re-run/unmount
    return ()=>{
      if(graphRef.current){ try{ graphRef.current.destroy(); }catch(e){} graphRef.current = null }
    }
  }, [result, currentLevel, layoutMode]);
  
  // Influence graph rendering for Level 3
  useEffect(()=>{
    if(!propagationResult || currentLevel !== 'level3') return;
    (async ()=>{
      try{
        const influenceGraph = propagationResult.influence_graph;
        if(!influenceGraph || !influenceGraph.nodes || !influenceGraph.edges) return;
        
        const container = document.getElementById('influence-graph');
        if(!container) return;
        
        const nodes = new DataSet(influenceGraph.nodes.map(n=>({
          id: n.id,
          label: n.label,
          value: n.degree || 1,
          title: `Degree: ${n.degree}, Betweenness: ${n.betweenness_centrality?.toFixed(3) || 0}`
        })));
        const edges = new DataSet(influenceGraph.edges.map(e=>({
          from: e.from,
          to: e.to,
          value: e.weight || 1,
          title: `Weight: ${e.weight || 1}`
        })));
        
        const data = {nodes, edges};
        const options = {
          physics: {stabilization: true, barnesHut: {gravitationalConstant: -2000}},
          nodes: {shape: 'dot', scaling: {min:10, max:30}, font: {size:12, color:'#e6eef8'}},
          edges: {color: 'rgba(255,255,255,0.3)', scaling: {min:1, max:5}, smooth: true},
          interaction: {hover:true, tooltipDelay: 100}
        };
        
        // Create a separate network instance for influence graph
        if(window.influenceNetwork){
          try{ window.influenceNetwork.destroy(); }catch(e){}
        }
        window.influenceNetwork = new Network(container, data, options);
        window.influenceNetwork.once('stabilizationIterationsDone', ()=>{
          try{ window.influenceNetwork.setOptions({physics:{enabled:false}}); window.influenceNetwork.fit(); }catch(e){}
        });
      }catch(e){
        console.error('influence graph load error', e);
      }
    })();
    return ()=>{
      if(window.influenceNetwork){ try{ window.influenceNetwork.destroy(); }catch(e){} window.influenceNetwork = null }
    }
  }, [propagationResult, currentLevel]);

  // helper to build chart data safely
  const buildSovBar = (sov) => {
    const labels = Object.keys(sov || {});
    const counts = labels.map(k => (sov[k].count || 0));
    return {labels, datasets: [{label: 'Mentions', data: counts, backgroundColor: labels.map((l,i)=>['#7c3aed','#06b6d4','#f97316'][i%3])}]}
  }

  const buildSentimentDonut = (sent) => {
    const buckets = sent?.buckets || {};
    const pos = buckets.positive || 0;
    const neu = buckets.neutral || 0;
    const neg = buckets.negative || 0;
    return {labels:['positive','neutral','negative'], datasets:[{data:[pos,neu,neg], backgroundColor:['#10b981','#fbbf24','#ef4444']}]} 
  }

  // graph toolbar actions
  const zoomIn = () => { if(graphRef.current) graphRef.current.moveTo({scale: graphRef.current.getScale() * 1.2}); }
  const zoomOut = () => { if(graphRef.current) graphRef.current.moveTo({scale: graphRef.current.getScale() / 1.2}); }
  const resetView = () => { if(graphRef.current) { graphRef.current.fit(); graphRef.current.unselectAll(); setSelectedNode(null);} }
  const toggleCluster = () => {
    if(!graphRef.current || !nodesRef.current) return;
    if(!clustered){
      try{
        graphRef.current.cluster({clusterCriteria:{process:function(childOptions, childParams){return childParams.degree < 2}, clusterNodeProperties:{label:'cluster', color:'#334155'}}});
        setClustered(true);
      }catch(e){console.warn('cluster',e)}
    } else {
      try{ graphRef.current.openCluster(); setClustered(false); }catch(e){console.warn('open cluster',e)}
    }
  }

  const searchAndFocus = (q) => {
    if(!nodesRef.current || !graphRef.current) return;
    const all = nodesRef.current.get();
    const found = all.find(n=> ((n.label||'') && (n.label||'').toLowerCase() === q.toLowerCase()) || ((n.label||'') && (n.label||'').toLowerCase().includes(q.toLowerCase())) || ((n.title||'') && (n.title||'').toLowerCase().includes(q.toLowerCase())));
    if(found){ graphRef.current.selectNodes([found.id]); graphRef.current.focus(found.id, {scale:1.6}); setSelectedNode(found);} else { alert('No node found: '+q); }
  }

  // simplify graph to top N nodes by mentions
  const simplifyGraph = (topN=50) => {
    if(!nodesRef.current || !edgesRef.current || !graphRef.current) return;
    const all = nodesRef.current.get();
    const sorted = all.slice().sort((a,b)=> (b.value||0)-(a.value||0)).slice(0, topN);
    const keep = new Set(sorted.map(n=>n.id));
    const newNodes = new DataSet(sorted);
    const allEdges = edgesRef.current.get();
    const newEdges = new DataSet(allEdges.filter(e=> keep.has(e.from) && keep.has(e.to)));
    try{
      graphRef.current.setData({nodes:newNodes, edges:newEdges});
    }catch(e){console.warn('simplify',e)}
  }

  // chart click handlers
  const handleBarClick = (evt, elems) => {
    if(!trackResult) return;
    const labels = Object.keys(trackResult.share_of_voice.share_of_voice || {});
    if(elems && elems.length){
      const idx = elems[0].index;
      const label = labels[idx];
      if(label) searchAndFocus(label);
      else {
        // try title fallback
        const first = Object.keys(trackResult.share_of_voice.share_of_voice || {})[0];
        if(first) searchAndFocus(first);
      }
    }
  }

  return (
    <div className="app">
      <header className="app-header">
        <div className="app-header-row">
          <div className="app-title">
            <h2>Social Intelligence Dashboard</h2>
            <div className="header-sub">Discover communities, entities, relationships and track competitors</div>
          </div>
          <div className="level-tabs">
            <button className={`level-btn ${currentLevel==='level1' ? 'active':''}`} onClick={()=>setCurrentLevel('level1')}>Level 1</button>
            <button className={`level-btn ${currentLevel==='level2' ? 'active':''} ${!level1Done ? 'disabled':''}`} onClick={()=>{ if(level1Done) setCurrentLevel('level2')}}>Level 2</button>
            <button className={`level-btn ${currentLevel==='level3' ? 'active':''} ${!level2Done ? 'disabled':''}`} onClick={()=>{ if(level2Done) setCurrentLevel('level3'); else alert('Complete Level 2 first')}}>Level 3</button>
          </div>
        </div>
      </header>

      <div className="controls">
        <input value={domain} onChange={e=>setDomain(e.target.value)} className="input" />
        <button onClick={submit} className="btn primary">{loading ? 'Discovering…' : 'Discover'}</button>
      </div>
      {loading && <div>Loading…</div>}

      {result && currentLevel === 'level1' && (
        <div className="layout">
          {/* metrics row: SOV and sentiment */}
          {trackResult && (
            <div className="metrics-row" style={{gridColumn:'1 / -1'}}>
              <div className="metric">
                <h5>Share of Voice</h5>
                <div className="value">Top mentions</div>
                <Bar data={buildSovBar(trackResult.share_of_voice.share_of_voice)} options={{plugins:{legend:{display:false}}}} onClick={handleBarClick} />
              </div>

              <div className="metric">
                <h5>Sentiment</h5>
                <div className="value">{trackResult.sentiment.total} posts</div>
                <Doughnut data={buildSentimentDonut(trackResult.sentiment)} options={{plugins:{legend:{position:'bottom'}}}} />
              </div>

              <div className="metric">
                <h5>Co-mentions</h5>
                <div className="value">{(trackResult.co_mentions.co_mentions || []).length}</div>
                <div className="legend">
                  {(trackResult.co_mentions.co_mentions || []).slice(0,3).map((c,idx)=> (
                    <div key={idx} className="item"><span className="swatch" style={{background: ['#7c3aed','#06b6d4','#f97316'][idx%3]}}></span>{c.pair.join(' & ')}</div>
                  ))}
                </div>
              </div>
            </div>
          )}

          <div className="main-col">
            <section className="card">
              <h3>Ranked Subreddits</h3>
              <ul className="ranked-list">
                {result.ranked_subreddits.map((s, idx)=> (
                  <li key={s.display_name} className="ranked-item" onClick={()=>{ searchAndFocus(s.display_name.replace(/^r\//i, '')); }} title={`Click to search graph for ${s.display_name}`}>
                    <div className="rank-pos">{idx+1}</div>
                    <div style={{display:'flex',flexDirection:'column'}}>
                      <div className="rank-title">{s.display_name_prefixed}</div>
                      <div style={{fontSize:13,color:'var(--muted)'}}>{s.title || ''}</div>
                    </div>
                    <div className="rank-meta">score: {s.business_value} — subs: {s.subscribers.toLocaleString()}</div>
                  </li>
                ))}
              </ul>
            </section>

            <section className="card">
              <h3>Top Posts</h3>
              {Object.entries(result.top5_posts_sample).map(([k,v])=> (
                <div key={k} className="mini-card">
                  <h4>{k}</h4>
                  <ul>
                    {v.map(p=> <li key={p.id}><strong>{p.title}</strong> ({p.num_comments} comments)</li>)}
                  </ul>
                </div>
              ))}
            </section>

            <section className="card">
              <h3>Entities</h3>
              <ul className="entity-list">
                {result.entities.entities.slice(0,30).map(e=> (
                  <li key={e.canonical}><strong>{e.canonical}</strong> <span className="muted">({e.aliases.slice(0,3).join(', ')})</span> <span className="pill">{e.mentions.length}</span></li>
                ))}
              </ul>
            </section>

            <section className="graph-card card">
              <h3>Relationship Graph</h3>
              <div className="graph-toolbar">
                <button className="tool-btn" onClick={zoomIn}>Zoom +</button>
                <button className="tool-btn" onClick={zoomOut}>Zoom -</button>
                <button className="tool-btn" onClick={resetView}>Reset</button>
                <button className="tool-btn" onClick={toggleCluster}>{clustered ? 'Open Clusters' : 'Cluster'}</button>
                <div className="graph-search">
                  <input className="input" placeholder="Find node..." onKeyDown={(e)=>{ if(e.key==='Enter') searchAndFocus(e.target.value)}} />
                </div>
                <div style={{marginLeft:8}}>
                  <select className="input" value={layoutMode} onChange={e=>setLayoutMode(e.target.value)} style={{width:160}}>
                    <option value="force">Force layout</option>
                    <option value="hierarchical">Hierarchy (directed)</option>
                  </select>
                </div>
              </div>
              <div id="graph-l1" className="graph" ></div>
                <div className="graph-legend">
                  <div className="item"><span className="swatch" style={{background:'#7c3aed'}}></span>High mentions (&gt;5)</div>
                  <div className="item"><span className="swatch" style={{background:'#06b6d4'}}></span>Medium mentions (3-5)</div>
                  <div className="item"><span className="swatch" style={{background:'#93c5fd'}}></span>Low mentions (&le;2)</div>
                </div>
              {selectedNode && (
                <div className="node-modal">
                  <div className="close" onClick={()=>setSelectedNode(null)}>✕</div>
                  <h4>{selectedNode.label}</h4>
                  <div className="aliases">{(selectedNode.title||'').slice(0,120)}</div>
                  <div><strong>Mentions:</strong> {selectedNode.value || 0}</div>
                  <div style={{marginTop:8}}>
                    <strong>Sample posts:</strong>
                    {(selectedNode.posts && selectedNode.posts.length) ? (
                      <ul style={{maxHeight:200,overflow:'auto',paddingLeft:12}}>
                        {selectedNode.posts.map((p,idx)=> (
                          <li key={idx} style={{marginBottom:8}}>
                            <div style={{fontWeight:700,color:'#e6eef8'}}>{p.title || '(no title)'}</div>
                            <div style={{fontSize:12,color:'#9aa4b2'}}>{p.subreddit} {p.id ? `• ${p.id}` : ''}</div>
                            <div style={{fontSize:13,color:'#cbd5e1',marginTop:4}}>{(p.snippet || '').slice(0,200)}</div>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <div style={{marginTop:6}}><a href="#" onClick={(e)=>{e.preventDefault(); alert('No sample posts available for this node')}}>No sample posts</a></div>
                    )}
                  </div>
                </div>
              )}
            </section>
          </div>

          <aside className="sidebar">
            <section className="card">
              <h3>Relationships (sample)</h3>
              <ul>
                {result.relationships_sample.map((r, idx)=> (
                  <li key={idx}><strong>{r.type}</strong>: {r.text.slice(0,150)}</li>
                ))}
              </ul>
            </section>
          </aside>

        </div>
      )}

      {/* Level 2 page: shown only when selected */}
      {currentLevel === 'level2' && (
        <div className="layout">
          <div className="main-col">
            <section className="card track-panel">
              <h3>Competitive Tracking (Level 2)</h3>
              <div className="track-controls">
                <input value={target} onChange={e=>setTarget(e.target.value)} className="input" />
                <input value={competitors} onChange={e=>setCompetitors(e.target.value)} className="input wide" />
                <button onClick={runTrack} className="btn" disabled={trackLoading}>{trackLoading ? 'Running…' : 'Run Track'}</button>
                <button onClick={()=>simplifyGraph(60)} className="btn" style={{marginLeft:8}}>Simplify Graph (top 60)</button>
                <button onClick={resetView} className="btn" style={{marginLeft:8}}>Reset Graph</button>
              </div>

              {trackResult && (
                <div className="track-results">
                  <h4>Share of Voice</h4>
                  <ul>
                    {Object.entries(trackResult.share_of_voice.share_of_voice).map(([k,v])=> (
                      <li key={k}>{k}: {v.count} mentions — share: {(v.share*100).toFixed(1)}%</li>
                    ))}
                  </ul>

                  <h4>Sentiment Summary</h4>
                  <div>Total posts analyzed: {trackResult.sentiment.total}</div>
                  <div>Buckets: {JSON.stringify(trackResult.sentiment.buckets)}</div>

                  <h4>Co-mentions</h4>
                  <ul>
                    {trackResult.co_mentions.co_mentions.map((c,idx)=> (
                      <li key={idx}>{c.pair.join(' & ')} — {c.count}</li>
                    ))}
                  </ul>

                  <h4>Anomalies</h4>
                  <div>{trackResult.anomalies.is_anomaly ? ('Anomaly detected — z=' + trackResult.anomalies.z_score.toFixed(2)) : 'No anomaly'}</div>

                  {/* charts and timeseries */}
                  <div style={{display:'flex',gap:12,marginTop:12}}>
                    <div style={{flex:1}}>
                      <Bar data={buildSovBar(trackResult.share_of_voice.share_of_voice)} options={{plugins:{legend:{display:false}}}} onClick={handleBarClick} />
                    </div>
                    <div style={{width:340}}>
                      <Doughnut data={buildSentimentDonut(trackResult.sentiment)} options={{plugins:{legend:{position:'bottom'}}}} />
                    </div>
                  </div>

                  {trackResult.timeseries && (
                    <div style={{marginTop:12}}>
                      <h4>Share-of-Voice Over Time</h4>
                      <Line data={{labels: trackResult.timeseries.dates, datasets: trackResult.timeseries.series.map((s,idx)=>({label:s.name,data:s.values, borderColor:['#7c3aed','#06b6d4','#f97316'][idx%3], backgroundColor:'rgba(0,0,0,0)'}))}} options={{plugins:{legend:{position:'bottom'}}}} />
                    </div>
                  )}
                </div>
              )}
            </section>

            <section className="graph-card card">
              <h3>Relationship Graph</h3>
              <div className="graph-toolbar">
                <button className="tool-btn" onClick={zoomIn}>Zoom +</button>
                <button className="tool-btn" onClick={zoomOut}>Zoom -</button>
                <button className="tool-btn" onClick={resetView}>Reset</button>
                <button className="tool-btn" onClick={toggleCluster}>{clustered ? 'Open Clusters' : 'Cluster'}</button>
                <div className="graph-search">
                  <input className="input" placeholder="Find node..." onKeyDown={(e)=>{ if(e.key==='Enter') searchAndFocus(e.target.value)}} />
                </div>
              </div>
              <div id="graph-l2" className="graph" ></div>
                <div className="graph-legend">
                  <div className="item"><span className="swatch" style={{background:'#7c3aed'}}></span>High mentions (&gt;5)</div>
                  <div className="item"><span className="swatch" style={{background:'#06b6d4'}}></span>Medium mentions (3-5)</div>
                  <div className="item"><span className="swatch" style={{background:'#93c5fd'}}></span>Low mentions (&le;2)</div>
                </div>
              {selectedNode && (
                <div className="node-modal">
                  <div className="close" onClick={()=>setSelectedNode(null)}>✕</div>
                  <h4>{selectedNode.label}</h4>
                  <div className="aliases">{(selectedNode.title||'').slice(0,120)}</div>
                  <div><strong>Mentions:</strong> {selectedNode.value || 0}</div>
                  <div style={{marginTop:8}}>
                    <strong>Sample posts:</strong>
                    {(selectedNode.posts && selectedNode.posts.length) ? (
                      <ul style={{maxHeight:200,overflow:'auto',paddingLeft:12}}>
                        {selectedNode.posts.map((p,idx)=> (
                          <li key={idx} style={{marginBottom:8}}>
                            <div style={{fontWeight:700,color:'#e6eef8'}}>{p.title || '(no title)'}</div>
                            <div style={{fontSize:12,color:'#9aa4b2'}}>{p.subreddit} {p.id ? `• ${p.id}` : ''}</div>
                            <div style={{fontSize:13,color:'#cbd5e1',marginTop:4}}>{(p.snippet || '').slice(0,200)}</div>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <div style={{marginTop:6}}><a href="#" onClick={(e)=>{e.preventDefault(); alert('No sample posts available for this node')}}>No sample posts</a></div>
                    )}
                  </div>
                </div>
              )}
            </section>
          </div>

          <aside className="sidebar">
            <section className="card">
              <h3>Relationships (sample)</h3>
              <ul>
                {result.relationships_sample.map((r, idx)=> (
                  <li key={idx}><strong>{r.type}</strong>: {r.text.slice(0,150)}</li>
                ))}
              </ul>
            </section>
          </aside>
        </div>
      )}

      {/* Level 3 page: advanced LLM insights */}
      {currentLevel === 'level3' && (
        <div className="layout">
          <div className="main-col">
            <section className="card">
              <h3>Level 3 — LLM Insights</h3>
              <div style={{display:'flex',gap:10,alignItems:'center',marginBottom:12}}>
                <button className="btn primary" onClick={()=>runLevel3(false)} disabled={!level2Done || level3Loading}>{level3Loading ? 'Running…' : 'Run Level 3'}</button>
                <button className="btn" onClick={()=>runLevel3(true)} disabled={!level2Done || level3Loading} style={{marginLeft:6}}>Run (debug)</button>
                {!level2Done && <div style={{color: 'var(--muted)', marginLeft:8}}>Complete Level 2 to enable Level 3</div>}
              </div>
              {level3JobId && (
                <div style={{marginTop:6,color:'var(--muted)'}}>Job: <strong style={{color:'#e6eef8'}}>{level3JobId}</strong> — status: {level3JobStatus}</div>
              )}

              {level3Result && (
                <div>
                  <h4>Extracted Relations</h4>
                  {Array.isArray(level3Result.relations) && level3Result.relations.length ? (
                    <ul>
                      {level3Result.relations.map((rel, idx)=> (
                        <li key={idx}><strong>{rel.type || rel.relation || 'relation'}</strong>: {rel.subject || rel.source || rel[0] || ''} → {rel.object || rel.target || rel[1] || ''} <div style={{color:'var(--muted)'}}>{rel.confidence ? `confidence: ${rel.confidence}` : ''}</div></li>
                      ))}
                    </ul>
                  ) : (<div>No relations returned</div>)}

                  {level3Result.raw && (
                    <div style={{marginTop:12}}>
                      <h4>Raw LLM Output (debug)</h4>
                      <pre style={{maxHeight:320,overflow:'auto',background:'#041021',padding:10,borderRadius:6,color:'#cbd5e1'}}>{JSON.stringify(level3Result.raw, null, 2)}</pre>
                    </div>
                  )}
                </div>
              )}
            </section>
          </div>

          <aside className="sidebar">
            <section className="card">
              <h3>Notes</h3>
              <div style={{color:'var(--muted)'}}>Level 3 runs an LLM extraction over the discovered posts (demo). Results may vary and are for exploration only.</div>
            </section>
          </aside>
        </div>
      )}

      <div style={{marginTop:20,fontSize:13,color:'#666'}}>
        <div>Notes:</div>
        <ul>
          <li>Data fetched from reddit public JSON endpoints.</li>
          <li>Entity resolution and relationships are simple rule-based demo implementations.</li>
        </ul>
      </div>
    </div>
  )
}

export default App;
