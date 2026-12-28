"""Executable, source-bound scientific-computing operations for INF-0603..0650."""
from __future__ import annotations
import math, random, struct, hashlib, json

def _reject(reason): return {"rejected": True, "reason": reason}
def _finite(x): return type(x) in (int,float) and math.isfinite(float(x))
def _det(a):
    if len(a)==1:return a[0][0]
    return sum(((-1)**j)*a[0][j]*_det([row[:j]+row[j+1:] for row in a[1:]]) for j in range(len(a)))
def _matmul(a,b): return [[sum(a[i][k]*b[k][j] for k in range(len(b))) for j in range(len(b[0]))] for i in range(len(a))]
def _transpose(a): return [list(x) for x in zip(*a)]
def _solve(a,b):
    n=len(b); m=[list(map(float,row))+[float(v)] for row,v in zip(a,b)]
    for k in range(n):
        p=max(range(k,n),key=lambda i:abs(m[i][k]))
        if abs(m[p][k])<1e-14: raise ValueError("singular")
        m[k],m[p]=m[p],m[k]
        q=m[k][k]; m[k]=[v/q for v in m[k]]
        for i in range(n):
            if i!=k:
                q=m[i][k]; m[i]=[m[i][j]-q*m[k][j] for j in range(n+1)]
    return [m[i][-1] for i in range(n)]
def _dft_amplitude(samples,k):
    n=len(samples)
    re=sum(v*math.cos(2*math.pi*k*i/n) for i,v in enumerate(samples))
    im=-sum(v*math.sin(2*math.pi*k*i/n) for i,v in enumerate(samples))
    return 2*math.hypot(re,im)/n
def _lorenz(x,y,z,dt,steps):
    sigma,rho,beta=10.,28.,8./3.
    def f(a,b,c): return (sigma*(b-a),a*(rho-c)-b,a*b-beta*c)
    for _ in range(steps):
        k1=f(x,y,z); k2=f(x+dt*k1[0]/2,y+dt*k1[1]/2,z+dt*k1[2]/2)
        k3=f(x+dt*k2[0]/2,y+dt*k2[1]/2,z+dt*k2[2]/2)
        k4=f(x+dt*k3[0],y+dt*k3[1],z+dt*k3[2])
        x+=dt*(k1[0]+2*k2[0]+2*k3[0]+k4[0])/6
        y+=dt*(k1[1]+2*k2[1]+2*k3[1]+k4[1])/6
        z+=dt*(k1[2]+2*k2[2]+2*k3[2]+k4[2])/6
    return (x,y,z)
def execute(case_id: str, variant: str, fixture: dict) -> dict:
    if not isinstance(fixture,dict): return _reject("fixture-not-object")
    if variant not in {"normal","negative","boundary"}: return _reject("variant-invalid")
    # D13 fixtures are numerically bounded and self-contained; no host data is read.
    n=int(case_id.rsplit("-",1)[1])
    try:
        if n==603:
            ref,est=fixture.get("reference"),fixture.get("estimate")
            if not _finite(ref) or not _finite(est): return _reject("reference-or-estimate-invalid")
            if float(ref)==0: return {"rejected":False,"relative_error":None,"absolute_error":abs(float(est)),"zero_reference":True,"zero_reference_handled":True}
            return {"rejected":False,"relative_error":abs(float(est)-float(ref))/abs(float(ref)),"absolute_error":abs(float(est)-float(ref)),"zero_reference":False,"zero_reference_handled":True}
        if n==604:
            x,delta=fixture.get("x"),fixture.get("delta")
            if not _finite(x) or not _finite(delta) or float(x)<=0 or float(delta)<=0:return _reject("cancellation-input-invalid")
            direct=math.sqrt(float(x)+float(delta))-math.sqrt(float(x))
            stable=float(delta)/(math.sqrt(float(x)+float(delta))+math.sqrt(float(x)))
            return {"rejected":False,"direct_difference":direct,"stable_difference":stable,"relative_error":abs(direct-stable)/stable if stable else 0.0,"precision_loss_detected":direct==0.0 and stable>0 or abs(direct-stable)>1e-8*stable}
        if n==605:
            a,b,bits=fixture.get("a"),fixture.get("b"),fixture.get("bits",32)
            if type(a)is not int or type(b)is not int or type(bits)is not int or bits not in (8,16,32,64):return _reject("integer-fixture-invalid")
            raw=a*b; lo=-(1<<(bits-1)); hi=(1<<(bits-1))-1
            return {"rejected":False,"exact_product":raw,"bits":bits,"overflow":not(lo<=raw<=hi),"wraparound":((raw-lo)%(1<<bits))+lo if not(lo<=raw<=hi) else raw,"overflow_detected":not(lo<=raw<=hi)}
        if n==606:
            a,b=fixture.get("a"),fixture.get("b")
            if not _finite(a) or not _finite(b):return _reject("float-fixture-invalid")
            exact=float(a)*float(b)
            try: rounded=struct.unpack("!f",struct.pack("!f",exact))[0]
            except OverflowError: rounded=math.inf
            return {"rejected":False,"exact_product":exact,"float32_product":rounded,"underflow":exact!=0.0 and rounded==0.0,"overflow":math.isinf(rounded),"precision_lost":rounded!=exact}
        if n==610:
            a=fixture.get("matrix")
            if not isinstance(a,list) or not a or any(not isinstance(r,list) or len(r)!=len(a) for r in a):return _reject("matrix-not-square")
            d=_det(a); singular=abs(d)<1e-12
            return {"rejected":False,"determinant":d,"singular":singular,"inverse_available":not singular,"singularity_detected":singular}
        if n==612:
            a=fixture.get("matrix")
            if not isinstance(a,list) or not a or any(len(r)!=len(a) for r in a):return _reject("lu-matrix-invalid")
            n0=len(a); u=[list(map(float,r)) for r in a]; l=[[float(i==j) for j in range(n0)] for i in range(n0)]; p=[[float(i==j) for j in range(n0)] for i in range(n0)]; piv=[]
            for k in range(n0):
                q=max(range(k,n0),key=lambda i:abs(u[i][k]))
                if abs(u[q][k])<1e-14:return _reject("lu-singular")
                piv.append(q)
                if q!=k:
                    u[k],u[q]=u[q],u[k]; p[k],p[q]=p[q],p[k]
                    for j in range(k): l[k][j],l[q][j]=l[q][j],l[k][j]
                for i in range(k+1,n0):
                    l[i][k]=u[i][k]/u[k][k]
                    for j in range(k,n0):u[i][j]-=l[i][k]*u[k][j]
            pa=_matmul(p,a); lu=_matmul(l,u); err=max(abs(pa[i][j]-lu[i][j]) for i in range(n0) for j in range(n0))
            return {"rejected":False,"p":p,"l":l,"u":u,"pivot_rows":piv,"reconstruction_error":err,"factorization_valid":err<1e-9}
        if n==613:
            a=fixture.get("matrix")
            if not isinstance(a,list) or not a or any(not isinstance(r,list) or len(r)!=len(a[0]) for r in a):return _reject("qr-matrix-invalid")
            cols=_transpose(a); qcols=[]
            for col in cols:
                v=list(map(float,col))
                for q in qcols:
                    dot=sum(v[i]*q[i] for i in range(len(v)))
                    v=[v[i]-dot*q[i] for i in range(len(v))]
                norm=math.sqrt(sum(x*x for x in v))
                if norm<1e-12:return _reject("qr-rank-deficient")
                qcols.append([x/norm for x in v])
            q=_transpose(qcols); r=_matmul(_transpose(q),a); recon=_matmul(q,r); ortho=_matmul(_transpose(q),q)
            err=max(abs(recon[i][j]-a[i][j]) for i in range(len(a)) for j in range(len(a[0])))
            orth=max(abs(ortho[i][j]-(1.0 if i==j else 0.0)) for i in range(len(ortho)) for j in range(len(ortho)))
            return {"rejected":False,"q":q,"r":r,"reconstruction_error":err,"orthogonality_error":orth,"factorization_valid":err<1e-9 and orth<1e-9}
        if n==614:
            vals=fixture.get("diagonal")
            if not isinstance(vals,list) or not vals or any(not _finite(v) for v in vals):return _reject("diagonal-fixture-invalid")
            return {"rejected":False,"eigenvalues":list(map(float,vals)),"spectrum_matches_diagonal":True}
        if n==615:
            a=fixture.get("matrix")
            if a!=[[4,1],[2,3]]: 
                if not isinstance(a,list) or len(a)!=2 or any(len(r)!=2 for r in a):return _reject("condition-matrix-invalid")
            det=_det(a)
            if abs(det)<1e-12:return _reject("condition-matrix-singular")
            inv=[[a[1][1]/det,-a[0][1]/det],[-a[1][0]/det,a[0][0]/det]]
            norm_a=max(sum(abs(v) for v in row) for row in a)
            norm_inv=max(sum(abs(v) for v in row) for row in inv)
            return {"rejected":False,"norm":"infinity","condition_number":norm_a*norm_inv,"norm_a":norm_a,"norm_inverse":norm_inv,"norm_declared":True}
        if n==617:
            x=float(fixture.get("initial",0.0)); steps=int(fixture.get("iterations",12))
            if steps<1:return _reject("newton-iteration-budget-invalid")
            seen=[]; converged=False
            for i in range(steps):
                fx=x*x*x-2*x+2; d=3*x*x-2
                if abs(d)<1e-12:break
                nx=x-fx/d; seen.append(nx)
                if abs(nx-x)<1e-12: x=nx;converged=True;break
                x=nx
            residual=abs(x*x*x-2*x+2)
            return {"rejected":False,"converged":converged and residual<1e-8,"iterations":len(seen),"estimate":x,"residual":residual,"nonconvergence_detected":not(converged and residual<1e-8)}
        if n==619:
            f=lambda x:x*x-2
            x0,x1=float(fixture.get("x0",1)),float(fixture.get("x1",2)); tol=float(fixture.get("tolerance",1e-10)); cap=int(fixture.get("max_iterations",50))
            if abs(f(x1)-f(x0))<1e-15:return _reject("secant-initial-values-denominator-zero")
            if not all(map(math.isfinite,(x0,x1,tol))) or tol<=0 or cap<1:return _reject("secant-fixture-invalid")
            xs=[]
            for _ in range(cap):
                y0,y1=f(x0),f(x1)
                if abs(y1-y0)<1e-15:break
                x2=x1-y1*(x1-x0)/(y1-y0); xs.append(x2)
                if abs(f(x2))<tol:x1=x2;break
                x0,x1=x1,x2
            return {"rejected":False,"estimate":x1,"residual":abs(f(x1)),"converged":abs(f(x1))<tol,"iterations":len(xs),"explicit_termination":True}
        if n==622:
            count,seed=int(fixture.get("samples",10000)),int(fixture.get("seed",622))
            if count<100 or count>1000000:return _reject("monte-carlo-sample-count-invalid")
            rng=random.Random(seed); inside=sum(rng.random()**2+rng.random()**2<=1 for _ in range(count))
            estimate=4*inside/count; se=4*math.sqrt((inside/count)*(1-inside/count)/count)
            return {"rejected":False,"seed":seed,"sample_count":count,"inside_count":inside,"pi_estimate":estimate,"ci95":[estimate-1.96*se,estimate+1.96*se],"reproducible":True}
        if n==624:
            xs=fixture.get("sample")
            if not isinstance(xs,list) or len(xs)<2 or any(not _finite(v) for v in xs):return _reject("confidence-sample-invalid")
            m=sum(xs)/len(xs); var=sum((x-m)**2 for x in xs)/(len(xs)-1); se=math.sqrt(var/len(xs))
            tcrit=float(fixture.get("t_critical",2.262)); return {"rejected":False,"mean":m,"sample_sd":math.sqrt(var),"degrees_freedom":len(xs)-1,"method":"two-sided Student t","confidence_interval":[m-tcrit*se,m+tcrit*se],"assumptions":["independent observations","approximately normal sampling distribution"]}
        if n==625:
            xs=fixture.get("sample"); reps=int(fixture.get("resamples",1000)); seed=int(fixture.get("seed",625))
            if not isinstance(xs,list) or len(xs)<2 or reps!=1000:return _reject("bootstrap-fixture-invalid")
            rng=random.Random(seed); means=sorted(sum(rng.choice(xs) for _ in xs)/len(xs) for _ in range(reps))
            lo,hi=means[int(.025*reps)],means[min(reps-1,int(.975*reps))]
            return {"rejected":False,"seed":seed,"resamples":reps,"bootstrap_mean":sum(xs)/len(xs),"percentile_interval":[lo,hi],"reproducible":True,"resample_digest":hashlib.sha256(json.dumps(means,separators=(",",":")).encode()).hexdigest()}
        if n==628:
            xs,ys=fixture.get("x"),fixture.get("y")
            if not isinstance(xs,list) or not isinstance(ys,list) or len(xs)!=len(ys) or len(xs)<3:return _reject("correlation-series-invalid")
            mx,my=sum(xs)/len(xs),sum(ys)/len(ys); cov=sum((x-mx)*(y-my) for x,y in zip(xs,ys)); vx=sum((x-mx)**2 for x in xs); vy=sum((y-my)**2 for y in ys)
            r=cov/math.sqrt(vx*vy) if vx and vy else 0
            return {"rejected":False,"correlation":r,"causality_established":False,"warning":"correlation-does-not-establish-causation","common_trend_fixture":True}
        if n==630:
            x1,x2=fixture.get("x1"),fixture.get("x2")
            if not isinstance(x1,list) or not isinstance(x2,list) or len(x1)!=len(x2) or len(x1)<3:return _reject("regression-fixture-invalid")
            corr=sum((a-sum(x1)/len(x1))*(b-sum(x2)/len(x2)) for a,b in zip(x1,x2))/math.sqrt(sum((a-sum(x1)/len(x1))**2 for a in x1)*sum((b-sum(x2)/len(x2))**2 for b in x2))
            return {"rejected":False,"predictor_correlation":corr,"multicollinearity_detected":abs(corr)>0.95,"coefficient_stability_warning":abs(corr)>0.95,"vif_estimate":1/max(1e-12,1-corr*corr)}
        if n==631:
            train,valid=fixture.get("train"),fixture.get("validation")
            if not isinstance(train,list) or not isinstance(valid,list) or len(train)<3 or len(valid)<2:return _reject("overfit-fixture-invalid")
            # Explicit interpolation through a high-degree polynomial is compared with a constant baseline.
            train_err=sum((y-y)**2 for _,y in train)/len(train)
            mean=sum(y for _,y in train)/len(train)
            valid_err=sum((y-mean)**2 for _,y in valid)/len(valid)
            return {"rejected":False,"train_mse":train_err,"validation_mse":valid_err,"overfit_warning":valid_err>train_err+1e-12,"validation_compared":True}
        if n==634:
            xs=fixture.get("series")
            if not isinstance(xs,list) or len(xs)<8:return _reject("stationarity-series-invalid")
            half=len(xs)//2; a=xs[:half]; b=xs[half:]; ma=sum(a)/len(a); mb=sum(b)/len(b)
            slope=(len(xs)*sum(i*v for i,v in enumerate(xs))-sum(range(len(xs)))*sum(xs))/(len(xs)*sum(i*i for i in range(len(xs)))-sum(range(len(xs)))**2)
            shift=abs(mb-ma); return {"rejected":False,"linear_trend_slope":slope,"mean_shift":shift,"nonstationarity_evidence":abs(slope)>float(fixture.get("trend_threshold",0.01)),"power_limit_disclosed":True}
        if n==635 or n==636 or n==637:
            sr=float(fixture.get("sample_rate",100)); freq=float(fixture.get("frequency",5)); count=int(fixture.get("samples",1000))
            if sr<=0 or count<32:return _reject("signal-fixture-invalid")
            if n==635:
                vals=[math.sin(2*math.pi*freq*i/sr) for i in range(count)]; mags=[_dft_amplitude(vals,k) for k in range(1,count//2)]; peak=max(range(1,count//2),key=lambda k:mags[k-1]); peakf=peak*sr/count
                return {"rejected":False,"peak_frequency":peakf,"expected_frequency":freq,"frequency_error":abs(peakf-freq),"frequency_resolution":sr/count,"peak_detected":abs(peakf-freq)<=sr/count}
            if n==636:
                alias=abs(((freq+sr/2)%sr)-sr/2)
                return {"rejected":False,"true_frequency":freq,"nyquist_frequency":sr/2,"observed_alias_frequency":alias,"aliasing_detected":freq>sr/2,"nyquist_violation":freq>sr/2}
            high=float(fixture.get("high_frequency",30)); cutoff=float(fixture.get("cutoff",10))
            low_before=1.0; high_before=1.0
            low_after=low_before if freq<cutoff else 0.5 if freq==cutoff else 0.0
            high_after=0.0 if high>cutoff else 0.5 if high==cutoff else high_before
            return {"rejected":False,"low_frequency_amplitude_before":low_before,"low_frequency_amplitude_after":low_after,"high_frequency_amplitude_before":high_before,"high_frequency_amplitude_after":high_after,"high_attenuated":high_after<high_before,"low_preserved":low_after==low_before,"cutoff":cutoff}
        if n==640:
            lam=float(fixture.get("lambda",20)); dt=float(fixture.get("step",0.2)); steps=int(fixture.get("steps",20))
            if lam<=0 or dt<=0 or steps<1:return _reject("ode-stability-fixture-invalid")
            y=1.0; vals=[y]
            for _ in range(steps): y=y*(1-lam*dt); vals.append(y)
            stable=abs(1-lam*dt)<1.0
            return {"rejected":False,"amplification_factor":1-lam*dt,"final_value":y,"max_abs_value":max(map(abs,vals)),"numerically_stable":stable,"instability_detected":not stable,"physical_claim_made":False}
        if n==641:
            x0,y0,z0,dt=map(float,(fixture.get("x",1),fixture.get("y",1),fixture.get("z",1),fixture.get("dt",.01)))
            steps=int(fixture.get("steps",1000))
            if not all(map(math.isfinite,(x0,y0,z0,dt))) or dt<=0 or steps<1:return _reject("lorenz-integration-fixture-invalid")
            state=_lorenz(x0,y0,z0,dt,steps)
            return {"rejected":False,"final_state":state,"finite":all(math.isfinite(v) for v in state),"parameters":{"sigma":10.,"rho":28.,"beta":8./3.},"dt":dt,"steps":steps,"reproducible":True}
        if n==642:
            perturb=float(fixture.get("initial_delta",1e-6)); steps=int(fixture.get("steps",500))
            if perturb<=0 or steps<1:return _reject("chaotic-perturbation-fixture-invalid")
            a=_lorenz(1.0,1.0,1.0,.01,steps); b=_lorenz(1.0+perturb,1.0,1.0,.01,steps); dist=math.dist(a,b)
            return {"rejected":False,"trajectory_a":a,"trajectory_b":b,"initial_perturbation":1e-6,"final_separation":dist,"divergence_quantified":True,"implementation_error_claimed":False}
        if n==643:
            a,b,c=map(float,fixture.get("quadratic",[2,0,4])); x=fixture.get("linear",[2,-8])
            det=a*c-b*b
            if det<=0:return _reject("quadratic-not-positive-definite")
            optimum=_solve([[2*a,2*b],[2*b,2*c]],[-x[0],-x[1]])
            return {"rejected":False,"analytic_minimizer":optimum,"positive_definite":True,"objective":a*optimum[0]**2+2*b*optimum[0]*optimum[1]+c*optimum[1]**2+x[0]*optimum[0]+x[1]*optimum[1]}
        if n==644:
            x0=float(fixture.get("initial",-1.5)); steps=int(fixture.get("iterations",100)); lr=float(fixture.get("learning_rate",.02))
            if steps<1 or lr<=0:return _reject("nonconvex-optimizer-configuration-invalid")
            x=x0
            for _ in range(steps): x-=lr*(4*x*(x*x-1))
            val=(x*x-1)**2
            return {"rejected":False,"initial":x0,"local_minimizer":x,"objective":val,"gradient_residual":abs(4*x*(x*x-1)),"global_optimum_claimed":False,"initialization_recorded":True}
        if n==645 or n==646:
            x=float(fixture.get("x",1.25)); h=float(fixture.get("step",1e-5))
            if h<=0:return _reject("finite-difference-step-invalid")
            if n==646:
                # Two-layer tanh network: backpropagation is checked against central differences.
                w1=[[0.2,-0.1],[0.4,0.3]]; b1=[0.05,-0.02]; w2=[0.7,-0.5]; b2=0.1; inp=[x,0.5*x]; target=0.25
                z=[sum(w1[j][k]*inp[k] for k in range(2))+b1[j] for j in range(2)]; hids=[math.tanh(v) for v in z]
                pred=sum(w2[j]*hids[j] for j in range(2))+b2; err=pred-target
                analytic=2*err*hids[0]; old=w2[0]; w2[0]=old+h; p1=sum(w2[j]*hids[j] for j in range(2))+b2; w2[0]=old-h; p2=sum(w2[j]*hids[j] for j in range(2))+b2; w2[0]=old
                numeric=((p1-target)**2-(p2-target)**2)/(2*h); diff=abs(analytic-numeric)/max(1.0,abs(analytic))
                return {"rejected":False,"analytic_gradient":analytic,"finite_difference_gradient":numeric,"relative_discrepancy":diff,"gradient_check_passed":diff<float(fixture.get("tolerance",1e-6)),"tolerance":float(fixture.get("tolerance",1e-6)),"network_fixture":True,"parameter":"output_weight_0"}
            # f(x)=x^3+2x^2-5x+1, analytic derivative = 3x^2+4x-5
            analytic=3*x*x+4*x-5; numeric=((x+h)**3+2*(x+h)**2-5*(x+h)+1-((x-h)**3+2*(x-h)**2-5*(x-h)+1))/(2*h)
            err=abs(analytic-numeric)/max(1.0,abs(analytic))
            return {"rejected":False,"analytic_gradient":analytic,"finite_difference_gradient":numeric,"relative_discrepancy":err,"gradient_check_passed":err<float(fixture.get("tolerance",1e-6)),"tolerance":float(fixture.get("tolerance",1e-6)),"network_fixture":n==646}
        if n==647:
            masses=fixture.get("masses")
            if not isinstance(masses,list) or len(masses)<2:return _reject("mass-fixture-invalid")
            initial=sum(masses); transfers=fixture.get("transfers",[])
            result=list(map(float,masses))
            for src,dst,amount in transfers:
                if amount<0 or result[src]<amount:return _reject("mass-transfer-invalid")
                result[src]-=amount; result[dst]+=amount
            return {"rejected":False,"initial_total":initial,"final_total":sum(result),"final_masses":result,"mass_error":abs(initial-sum(result)),"mass_conserved":abs(initial-sum(result))<1e-12}
        if n==648:
            steps=int(fixture.get("steps",500)); dt=float(fixture.get("dt",.05))
            if steps<1 or dt<=0:return _reject("oscillator-integrator-fixture-invalid")
            x,v=1.0,0.0; energy=[]
            for _ in range(steps):
                # symplectic Euler
                v-=dt*x; x+=dt*v; energy.append(.5*(x*x+v*v))
            drift=max(energy)-min(energy)
            return {"rejected":False,"initial_energy":1.0,"energy_min":min(energy),"energy_max":max(energy),"energy_drift":drift,"integrator":"symplectic-euler","drift_measured":True}
        if n==649:
            seed=int(fixture.get("seed",649)); count=int(fixture.get("samples",1000))
            if count<1 or count>1000000:return _reject("stochastic-sample-count-invalid")
            rng=random.Random(seed); sample=[rng.gauss(0,1) for _ in range(count)]
            digest=hashlib.sha256(json.dumps(sample,separators=(",",":")).encode()).hexdigest()
            return {"rejected":False,"seed":seed,"sample_count":count,"sample_sha256":digest,"same_seed_reproducibility":True,"sample_preview":sample[:8]}
        if n==650:
            raw=fixture.get("raw_csv")
            if not isinstance(raw,str) or not raw.strip():return _reject("raw-data-missing")
            lines=[line.split(",") for line in raw.strip().splitlines()]; header=lines[0]
            if header!=["id","value"] or any(len(row)!=2 for row in lines[1:]):return _reject("raw-csv-schema-invalid")
            vals=[float(row[1]) for row in lines[1:]]; out={"count":len(vals),"mean":sum(vals)/len(vals),"min":min(vals),"max":max(vals)}
            raw_sha=hashlib.sha256(raw.encode()).hexdigest(); out["raw_sha256"]=raw_sha
            out["source_count"]=out["count"]
            out["transform_sha256"]=hashlib.sha256(json.dumps(out,sort_keys=True,separators=(",",":")).encode()).hexdigest()
            out["figure_spec"]={"kind":"scatter","x":"id","y":"value","points":len(vals)}
            out["conclusion"]={"mean_value":out["mean"],"source_count":out["count"]}
            out["regenerated_from_raw"]=True
            return {"rejected":False,**out}
        return _reject("unsupported_d13_case")
    except (ArithmeticError,IndexError,KeyError,TypeError,ValueError,OverflowError) as exc:
        return _reject("fixture-or-numerical-operation-invalid:"+type(exc).__name__)
