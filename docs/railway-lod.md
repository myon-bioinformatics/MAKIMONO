# Railway LOD: a sparse public transport input

Source: [鉄道駅LOD](https://uedayou.net/jrslod/) (CC BY-SA 4.0);
[author's RDF structure and SPARQL examples](https://zenn.dev/uedayou/articles/39b23993dc9b53).
The provider's [graph implementation](https://github.com/uedayou/jrslod-mcp-server/blob/d6f93eb9f62926668bbfa5610993c2bdb478415e/src/profiles/jrslod/graph/railGraph.ts)
confirms P197 adjacency and P833 transfer relations. These are topology, not a timetable.

Use the existing `makimono-source` dispatcher with provider `railway-lod`,
operation `query`, arguments `{"kind":"station","offset":0,"limit":1000}`.
Repeat for `ride`, `transfer`, `redirect`. The returned fixed URL and Accept header
are for the caller's existing QueRyu acquisition; save exact response bytes
and evidence in CaChereCyCle. Keep requesting consecutive pages until a short
page for each kind (including an empty final page when needed). No automatic
network call is added. For large inputs, call the Python adapter directly
rather than exceeding the existing source CLI request limit.

Pass the saved UTF-8 SPARQL JSON texts as `pages` to operation `graph`. The
result keeps station IRIs, name, line, company, geohash, directed relation
evidence and page hashes; unbound metadata and pagination gaps are not silently
filled in. A complete page sequence is not a proof of a consistent snapshot.
Preserve attribution and CC BY-SA 4.0 for adapted data when redistributing.

## Consumer / RFP

* MAKIMONO owns the source projection only; QueRyu owns acquisition and
  CaChereCyCle owns exact byte storage (existing BinaryCache, round-trip test).
* ONTO owns weighted shortest paths and vector search. Keep observed topology
  separate from estimates: P197 is a rail adjacency, P833 is a transfer,
  redirects are identity links, not travel. Do not infer edges from names or
  geohashes. Resolve ambiguous station identities before search.
* Initial duration model: for each evidenced ride, use an explicitly declared
  distance basis and speed, plus stop dwell as appropriate; transfers use
  distinct walking and wait assumptions. Nonnegative seconds are weights
  for ONTO's Dijkstra / multi-source Dijkstra. Unknown weights and unresolved
  IDs stay unknown; do not use them as zero-cost edges. Geohash distance is
  an approximation, not observed railway length. A departure time plus an
  estimated duration is an ETA, not an actual scheduled arrival.
* [National railway frequency data 2026](https://gtfs-gis.jp/railway_honsu/)
  (CC BY 4.0) supplies operating distance and weekday frequency for sections,
  not necessarily adjacent stations or weekend services. GTFS can supply
  measured schedule intervals where available. Never assert an inferred
  first/last train or scheduled arrival from average frequencies.
* Portfolio only displays duration and optional estimated departure/arrival
  on existing #maps; no map, new page, or independent path engine. The
  arrival-time field on a weighted graph is a discrete first-arrival wave;
  a continuous FFSS/SSIS solver is unnecessary for this first stage.

This change contains synthetic offline tests only. Live acquisition, full
national coverage, numerical duration calibration, integration into ONTO,
PSWB and Portfolio, and real-world benchmark comparisons are not yet verified.
