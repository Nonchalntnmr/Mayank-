"""SIMULATION, not a measurement of the deployed router. Adapted from Agent 07's h4_sim.py.
H4 simulation. Imports the real decide.choose_arm; everything else (environment, learner state) is simulated here.
NOT the deployed router. Parameters fitted to stored cw2 test-live statistics (see section 11)."""
import math, random, sys, statistics as st
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2] / "src"))
from pcim.kernel import decide
W=decide.Weights()


def choose_sampled(arms, rng, w):
    """The rule before this change: latency drawn from its spread."""
    scores = {}
    for arm in arms:
        p = rng.betavariate(max(arm.a, 1e-3), max(arm.b, 1e-3))
        secs = math.exp(rng.gauss(arm.lat_mean, max(arm.lat_sd, 1e-3))) / 1000
        scores[arm.key] = p * w.reward - w.per_usd * arm.cost - w.per_second * secs
    return max(scores, key=scores.get), scores
TRUE={"haiku":dict(p=0.7375,cost=0.1924/240,m=math.log(4145),sd=math.log(10732/4145)/1.645),
      "sonnet":dict(p=0.875,cost=5.8248/240,m=math.log(3946),sd=math.log(26297/3946)/1.645)}
def ES(t): return math.exp(t["m"]+t["sd"]**2/2)/1000
U={k:W.reward*t["p"]-W.per_usd*t["cost"]-W.per_second*ES(t) for k,t in TRUE.items()}
BEST=max(U,key=U.get); GAP=U[BEST]-min(U.values())
def run(seed,T,variant):
    rng=random.Random(seed); env=random.Random(seed+10**6)
    S={k:dict(a=1.0,b=1.0,n=0,cost=0.0,ln=0,lm=0.0,l2=0.0) for k in TRUE}
    picks=[]
    for t in range(T):
        arms=[]
        for k,s in S.items():
            sd=math.sqrt(s["l2"]/(s["ln"]-1)) if s["ln"]>1 else 0.6   # as RunContext.arm_views
            mean=s["lm"] if s["ln"] else math.log(2000.0)
            arms.append(decide.Arm(k,s["a"],s["b"],mean,sd,s["cost"],True,s["ln"]))
        k,_=(choose_sampled if variant=="sampled-latency" else decide.choose_arm)(arms,rng,W); picks.append(k)
        tr=TRUE[k]; s=S[k]
        ok=env.random()<tr["p"]; ms=math.exp(env.gauss(tr["m"],tr["sd"]))
        s["a"]+=ok; s["b"]+=not ok; s["n"]+=1; s["cost"]+=(tr["cost"]-s["cost"])/s["n"]
        x=math.log(ms); s["ln"]+=1; d=x-s["lm"]; s["lm"]+=d/s["ln"]; s["l2"]+=d*(x-s["lm"])
    return picks
if __name__=="__main__":
    print("true utilities",{k:round(v,4) for k,v in U.items()},"best",BEST,"gap",round(GAP,4))
    T=5000; seeds=range(20)
    for variant in ("sampled-latency","posterior-mean-latency"):
        late=[];reg=[]
        for sd in seeds:
            pk=run(sd,T,variant)
            late.append(sum(p!=BEST for p in pk[-1000:])/1000)
            reg.append(sum(GAP for p in pk if p!=BEST))
        f=lambda x:f"mean {st.mean(x):.4f} sd {st.stdev(x):.4f} min {min(x):.4f} max {max(x):.4f}"
        print(variant,"| share dominated arm, last 1000 of",T,":",f(late),"| cumulative regret:",f(reg))
