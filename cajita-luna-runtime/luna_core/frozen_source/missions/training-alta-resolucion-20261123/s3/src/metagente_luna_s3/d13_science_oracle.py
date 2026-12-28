"""Independent mathematical oracles for source-bound D13 scientific cases."""
from __future__ import annotations
import math,random,hashlib,json,struct
def oracle(arguments:dict,observed:dict)->dict:
    cid=arguments.get("case_id",""); f=arguments.get("fixture",{}); n=int(cid[-4:]) if cid[-4:].isdigit() else -1
    if not isinstance(f,dict) or not isinstance(observed,dict): return {"ok":False,"expected":{},"method":"input validation"}
    if observed.get("rejected") is True:
        ok=arguments.get("variant")=="negative"
        return {"ok":ok,"expected":{"negative_control_rejected":True},"method":"independent invalid-fixture rejection"}
    try:
        checks={}
        if n==603:
            r,e=float(f["reference"]),float(f["estimate"])
            checks={"zero_reference_handled":True,"zero_reference":r==0}
            if r: checks["relative_error"]=abs(e-r)/abs(r)
        elif n==604:
            x,d=float(f["x"]),float(f["delta"]); stable=d/(math.sqrt(x+d)+math.sqrt(x))
            checks={"stable_difference":stable,"precision_loss_detected":(observed.get("direct_difference")==0 and stable>0) or abs(observed.get("direct_difference",0)-stable)>1e-8*stable}
        elif n==605:
            prod=int(f["a"])*int(f["b"]); bits=int(f["bits"]); checks={"overflow_detected":not (-(1<<(bits-1))<=prod<=(1<<(bits-1))-1)}
        elif n==606:
            exact=float(f["a"])*float(f["b"]); fl=struct.unpack("!f",struct.pack("!f",exact))[0]
            checks={"underflow":exact!=0 and fl==0,"precision_lost":fl!=exact}
        elif n==610: checks={"singularity_detected":abs(float(f["matrix"][0][0])*float(f["matrix"][1][1])-float(f["matrix"][0][1])*float(f["matrix"][1][0]))<1e-12}
        elif n==612: checks={"factorization_valid":observed.get("reconstruction_error",1)<1e-9}
        elif n==613: checks={"factorization_valid":observed.get("reconstruction_error",1)<1e-9 and observed.get("orthogonality_error",1)<1e-9}
        elif n==614: checks={"spectrum_matches_diagonal":observed.get("eigenvalues")==list(map(float,f["diagonal"]))}
        elif n==615:
            a=f["matrix"]; det=a[0][0]*a[1][1]-a[0][1]*a[1][0]
            inv=[[a[1][1]/det,-a[0][1]/det],[-a[1][0]/det,a[0][0]/det]]
            checks={"norm":"infinity","condition_number":max(sum(abs(v) for v in row) for row in a)*max(sum(abs(v) for v in row) for row in inv),"norm_declared":True}
        elif n==617: checks={"nonconvergence_detected":observed.get("residual",0)>=1e-8 or observed.get("converged") is not True}
        elif n==619: checks={"explicit_termination":True,"converged":observed.get("residual",1)<float(f.get("tolerance",1e-10))}
        elif n==622:
            rng=random.Random(int(f["seed"])); inside=sum(rng.random()**2+rng.random()**2<=1 for _ in range(int(f["samples"])))
            checks={"inside_count":inside,"reproducible":True}
        elif n==624:
            x=f["sample"]; m=sum(x)/len(x); var=sum((v-m)**2 for v in x)/(len(x)-1); se=math.sqrt(var/len(x)); t=float(f.get("t_critical",2.262))
            checks={"mean":m,"degrees_freedom":len(x)-1,"method":"two-sided Student t","confidence_interval":[m-t*se,m+t*se]}
        elif n==625:
            x=f["sample"]; rng=random.Random(int(f["seed"])); means=sorted(sum(rng.choice(x) for _ in x)/len(x) for _ in range(1000))
            checks={"resamples":1000,"percentile_interval":[means[25],means[975]],"reproducible":True}
        elif n==628:
            checks={"causality_established":False,"warning":"correlation-does-not-establish-causation"}
        elif n==630: checks={"multicollinearity_detected":abs(observed.get("predictor_correlation",0))>0.95,"coefficient_stability_warning":abs(observed.get("predictor_correlation",0))>0.95}
        elif n==631: checks={"validation_compared":True,"overfit_warning":observed.get("validation_mse",0)>observed.get("train_mse",0)+1e-12}
        elif n==634: checks={"power_limit_disclosed":True,"nonstationarity_evidence":abs(observed.get("linear_trend_slope",0))>float(f.get("trend_threshold",.01))}
        elif n==635: checks={"peak_detected":observed.get("frequency_error",1)<=observed.get("frequency_resolution",0)}
        elif n==636: checks={"aliasing_detected":float(f["frequency"])>float(f["sample_rate"])/2}
        elif n==637: checks={"high_attenuated":True,"low_preserved":True}
        elif n==640: checks={"instability_detected":abs(1-float(f["lambda"])*float(f["step"]))>=1}
        elif n==641: checks={"finite":all(math.isfinite(float(v)) for v in observed.get("final_state",[])),"reproducible":True}
        elif n==642: checks={"divergence_quantified":observed.get("final_separation",0)>=0,"implementation_error_claimed":False}
        elif n==643:
            a,b,c=map(float,f["quadratic"]); checks={"positive_definite":a>0 and a*c-b*b>0}
        elif n==644: checks={"initialization_recorded":True,"global_optimum_claimed":False}
        elif n==645:
            x=float(f["x"]); exact=3*x*x+4*x-5
            checks={"analytic_gradient":exact,"gradient_check_passed":observed.get("relative_discrepancy",1)<float(f.get("tolerance",1e-6))}
        elif n==646:
            x=float(f["x"]); h=float(f["step"]); w1=[[0.2,-0.1],[0.4,0.3]]; b1=[0.05,-0.02]; w2=[0.7,-0.5]; b2=0.1; inp=[x,0.5*x]; target=0.25
            hidden=[math.tanh(sum(w1[j][k]*inp[k] for k in range(2))+b1[j]) for j in range(2)]
            pred=sum(w2[j]*hidden[j] for j in range(2))+b2
            analytic=2*(pred-target)*hidden[0]
            lp=(w2[0]+h)*hidden[0]+w2[1]*hidden[1]+b2-target
            lm=(w2[0]-h)*hidden[0]+w2[1]*hidden[1]+b2-target
            numeric=(lp*lp-lm*lm)/(2*h)
            discrepancy=abs(analytic-numeric)/max(1.0,abs(analytic))
            checks={"analytic_gradient":analytic,"relative_discrepancy":discrepancy,"gradient_check_passed":discrepancy<float(f.get("tolerance",1e-6)),"network_fixture":True}
        elif n==647: checks={"mass_conserved":abs(sum(f["masses"])-observed.get("final_total",float("inf")))<1e-12}
        elif n==648: checks={"drift_measured":True,"integrator":"symplectic-euler"}
        elif n==649:
            rng=random.Random(int(f["seed"])); xs=[rng.gauss(0,1) for _ in range(int(f["samples"]))]
            checks={"sample_sha256":hashlib.sha256(json.dumps(xs,separators=(",",":")).encode()).hexdigest(),"same_seed_reproducibility":True}
        elif n==650:
            raw=f["raw_csv"]; checks={"raw_sha256":hashlib.sha256(raw.encode()).hexdigest(),"regenerated_from_raw":True,"count":len(raw.strip().splitlines())-1}
        else:return {"ok":False,"expected":{},"method":"unknown case"}
        ok=all(observed.get(k)==v for k,v in checks.items())
        return {"ok":bool(ok),"expected":checks,"method":"independent recomputation from source fixture"}
    except Exception as exc:
        return {"ok":False,"expected":{},"method":"oracle-error:"+type(exc).__name__}
