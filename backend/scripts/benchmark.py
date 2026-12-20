"""Synthetic scale benchmark: python scripts/benchmark.py  (writes to /tmp/bench)."""
import os, pathlib
HERE = pathlib.Path(__file__).resolve().parent
os.makedirs("/tmp/bench", exist_ok=True)
os.chdir("/tmp/bench")
GEN = r"""
import random
N=300; step=0.01; lat0, lon0 = 10.0, 60.0
random.seed(1)
with open("grid.osm","w") as f:
    f.write('<?xml version="1.0"?>\n<osm version="0.6">\n')
    for i in range(N):
        for j in range(N):
            f.write(f'<node id="{i*N+j+1}" version="1" lat="{lat0+i*step+random.uniform(-0.002,0.002):.6f}" lon="{lon0+j*step+random.uniform(-0.002,0.002):.6f}"/>\n')
    wid=1
    for i in range(N):
        hw = "trunk" if i%10==0 else "tertiary"
        f.write(f'<way id="{wid}" version="1">'+"".join(f'<nd ref="{i*N+j+1}"/>' for j in range(N))+f'<tag k="highway" v="{hw}"/><tag k="ref" v="R{i}"/></way>\n'); wid+=1
    for j in range(N):
        hw = "primary" if j%10==0 else "tertiary"
        f.write(f'<way id="{wid}" version="1">'+"".join(f'<nd ref="{i*N+j+1}"/>' for i in range(N))+f'<tag k="highway" v="{hw}"/><tag k="ref" v="C{j}"/></way>\n'); wid+=1
    f.write('</osm>\n')
"""
BENCH = r"""
import os, sys, time, random
os.environ.update(DATABASE_URL="sqlite:////tmp/bench/bench.db", DATA_DIR="/tmp/bench/data", SECRET_KEY="x"*40, STATIC_DIR="")
sys.path.insert(0, "__BACKEND__")
from app.db import Base, engine, SessionLocal
from app.models import Hospital
Base.metadata.drop_all(engine); Base.metadata.create_all(engine)
from app.services.network import import_roads, get_config
from app.services import coverage
from app.services.dispatch import run_dispatch
import resource
t=time.time()
with SessionLocal() as db: meta=import_roads(db, "/tmp/bench/grid.osm")
print(f"import: {time.time()-t:.1f}s  nodes={meta['nodes']} edges={meta['edges']} segments={meta['segments']}")
random.seed(2)
with SessionLocal() as db:
    for k in range(400):
        lvl = random.random()
        db.add(Hospital(name=f"H{k}", lat=10+random.uniform(0,3), lon=60+random.uniform(0,3), emergency_24x7=True,
              has_ct=lvl<0.1, general_surgery=lvl<0.4, has_xray=lvl<0.5, orthopaedics=lvl<0.1, scheme_designated="yes"))
    db.commit(); get_config(db)
    run=coverage.create_run(db, None)
t=time.time(); coverage.execute_run(run.id); print(f"coverage run: {time.time()-t:.1f}s")
with SessionLocal() as db:
    from app.models import CoverageRun
    r=db.get(CoverageRun, run.id); print(" status", r.status, r.summary["overall"]["coverage_pct"] if r.summary else r.error)
    cfg=get_config(db)
    ts=[]
    for _ in range(5):
        t=time.time(); res=run_dispatch(db,cfg,10+random.uniform(0.2,2.8),60+random.uniform(0.2,2.8),"critical",None); ts.append(time.time()-t)
    print(f"dispatch: median {sorted(ts)[2]*1000:.0f} ms (max {max(ts)*1000:.0f} ms), top eta {res['recommendations'][0]['eta_min']} min")
    t=time.time(); fc=coverage.segments_geojson(db, r); print(f"segments geojson: {time.time()-t:.1f}s, {len(fc['features'])} features")
    t=time.time(); g=coverage.gaps(db, r, 20); print(f"gaps: {time.time()-t:.1f}s")
    t=time.time(); w=coverage.what_if(db,[{"lat":11.5,"lon":61.5}]); print(f"what-if: {time.time()-t:.1f}s")
print(f"peak memory: {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024:.0f} MB")
"""
exec(compile(GEN, "gen", "exec"))
exec(compile(BENCH.replace("__BACKEND__", str(HERE.parent)), "bench", "exec"))
