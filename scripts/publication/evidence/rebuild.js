/* Independent reconstruction of the published market from raw resource use.
 * This kernel reads no stored ranks, recipes, SPI or throughput values. */
"use strict";

/**
 * @typedef {{model:string, effort:string, p:string, use:string}} Route
 * @typedef {{row:Route, x:number}} Flow
 * @typedef {{d:number, p:number, recipe:Flow[]}} Vertex
 * @typedef {{hull:Vertex[], index:number, raw:number, single:boolean, area:number,
 *            best:number, kappa:number|null, premium:number|null, bestOverI:number|null}} Projection
 */

/**
 * Integrate F(q) = q/d(q) on one efficient segment. In local coordinates
 * u in [0,1], d = a.d (1 + r u). L and M integrate 1 and u, respectively,
 * against 1/(1 + r u). The origin segment has constant throughput.
 * @param {Vertex} a @param {Vertex} b @returns {number}
 */
function segmentArea(a,b) {
  if(a.d===0) return b.p*b.p/b.d;
  const width=b.p-a.p,r=(b.d-a.d)/a.d;
  const L=Math.log1p(r)/r;
  // Avoid cancellation for adjacent settings with nearly equal debits.
  const M=r<0.001 ? .5-r*(1/3-r*(1/4-r*(1/5-r/6))) : (1-L)/r;
  return width/a.d*(a.p*L+width*M);
}

/**
 * @param {Route[]} menu
 * @returns {Projection}
 */
function rebuild(menu) {
  const columns = menu.map(row => {
    /** @type {Record<string,number>} */
    const use = JSON.parse(row.use);
    const d = Math.max(...Object.values(use));
    return {row, use, d};
  });
  const pools = [...new Set(columns.flatMap(col => Object.keys(col.use)))];
  const single = pools.some(pool => columns.every(col => col.use[pool] === col.d));
  /** @type {Vertex[]} */
  const points = columns.map(({row,d}) => ({
    d, p:Number(row.p), recipe:[{row, x:1/d}]
  }));
  if (!single) {
    // All non-collinear products in the frozen release have two pools.
    if (pools.length !== 2) throw Error("This independently implemented check requires one common limiting pool or exactly two resource constraints.");
    const [u,v] = pools;
    for (let i=0; i<columns.length; i++) {
      const a = columns[i];
      for (let j=i+1; j<columns.length; j++) {
        const b = columns[j];
        const au = a.use[u] || 0, av = a.use[v] || 0;
        const bu = b.use[u] || 0, bv = b.use[v] || 0;
        const det = au*bv - av*bu;
        if (!det) continue;
        const x = (bv-bu)/det, y = (au-av)/det;
        if (x<=0 || y<=0) continue;
        const n = x+y;
        points.push({d:1/n, p:(x*Number(a.row.p)+y*Number(b.row.p))/n,
          recipe:[{row:a.row,x}, {row:b.row,x:y}]});
      }
    }
  }
  points.sort((a,b) => a.d-b.d || b.p-a.p);
  /** @type {Vertex[]} */
  const hull = [{d:0,p:0,recipe:[]}];
  for (const point of points) {
    const prev = hull.at(-1);
    if (point.p<=prev.p || point.d===prev.d) continue;
    while (hull.length>1) {
      const a = hull.at(-2), b = hull.at(-1);
      if ((b.p-a.p)*(point.d-b.d) > (point.p-b.p)*(b.d-a.d)) break;
      hull.pop();
    }
    hull.push(point);
  }
  let index=0, raw=0, area=0, best=0;
  for (let j=1; j<hull.length; j++) {
    const a = hull[j-1], b = hull[j];
    index += (b.p-a.p)**2/(b.d-a.d);
    raw = Math.max(raw,b.p/b.d);
    area += segmentArea(a,b);
    best = Math.max(best,b.p*b.p/b.d);
  }
  return {hull,index,raw,single,area,best,
    premium:index>0?area/index-1:null,
    bestOverI:index>0?best/index:null,
    kappa:index>0?hull.at(-1).p/Math.sqrt(hull[1].d*index):null};
}

/**
 * Task shares, not calendar shares, interpolate normalized debits.
 * @param {Vertex[]} hull
 * @param {number} q
 * @returns {{p:number, starts:number, passes:number, recipe:Flow[]}|null}
 */
function dispatchAt(hull,q) {
  if (hull.length<2 || q>hull.at(-1).p+1e-14) return null;
  const j = hull.findIndex((point,i) => i>0 && point.p+1e-14>=q);
  const a = hull[j-1], b = hull[j];
  const t = j===1 ? 1 : Math.min(1,Math.max(0,(q-a.p)/(b.p-a.p)));
  const d = (1-t)*a.d+t*b.d, p = (1-t)*a.p+t*b.p;
  /** @type {Map<Route, number>} */
  const mass = new Map();
  for (const {row,x} of a.recipe) mass.set(row,(1-t)*x*a.d);
  for (const {row,x} of b.recipe) mass.set(row,(mass.get(row)||0)+t*x*b.d);
  const recipe = Array.from(mass, ([row,weight]) => ({row,x:weight/d})).filter(r=>r.x>0);
  return {p,starts:1/d,passes:p/d,recipe};
}

/** @param {number} observed @param {number} reference @returns {number} */
function discrepancy(observed, reference) {
  return Math.abs(observed-reference)/Math.max(1,Math.abs(reference));
}
