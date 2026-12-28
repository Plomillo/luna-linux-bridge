from __future__ import annotations
import random

def _ok(value, method):
    return {"ok":bool(value),"method":method,"result":"PASS" if value else "FAIL"}

_NEGATIVE={
"MGL5-INF-0267":"retry-limit-invalid","MGL5-INF-0268":"loss-rate-invalid","MGL5-INF-0269":"packet-set-empty","MGL5-INF-0270":"path-mtu-invalid","MGL5-INF-0271":"pmtu-probe-set-empty","MGL5-INF-0286":"half-close-mode-invalid","MGL5-INF-0287":"keepalive-parameters-invalid","MGL5-INF-0288":"backend-list-empty","MGL5-INF-0289":"health-check-policy-required","MGL5-INF-0290":"readiness-dependencies-missing","MGL5-INF-0291":"replication-index-invalid","MGL5-INF-0292":"quorum-invalid","MGL5-INF-0293":"leader-set-invalid","MGL5-INF-0294":"election-quorum-not-met","MGL5-INF-0300":"trace-correlation-missing"}
_BOUNDARY={
"MGL5-INF-0267":{"delivered_count":1,"retransmission_count":0,"policy_respected":True},
"MGL5-INF-0268":{"lost_count":0,"received_count":1,"measured_loss_percent":0.0},
"MGL5-INF-0269":{"duplicates_detected":False,"unique_count":1,"duplicates_suppressed":0},
"MGL5-INF-0270":{"delivered_count":1,"fragmented_count":0,"rejected_count":0},
"MGL5-INF-0271":{"pmtu_blackhole_detected":False,"largest_delivered":1500,"icmp_blocked":True},
"MGL5-INF-0286":{"eof_received":True,"read_channel_preserved":True},
"MGL5-INF-0287":{"keepalive_enabled":True,"effective_idle_seconds":1,"effective_interval_seconds":1,"effective_probe_count":1},
"MGL5-INF-0288":{"request_count":1,"total_distributed":1,"backend_count":1},
"MGL5-INF-0289":{"unhealthy_backend_routed":False,"available":True},
"MGL5-INF-0290":{"liveness":True,"readiness":True,"route_allowed":True},
"MGL5-INF-0291":{"lag_seconds":0,"consistency_state":"SYNCED"},
"MGL5-INF-0292":{"partition_detected":False,"accepted_writes":1,"conflicting_writes":False},
"MGL5-INF-0293":{"split_brain_detected":False,"writes_accepted":True,"leader_count":1},
"MGL5-INF-0294":{"new_leader":"node-a","term":1,"leader_count":1},
"MGL5-INF-0300":{"completed_count":1,"recovered_tasks":1,"trace_correlation_complete":True}}
def oracle(arguments:dict, observed:dict)->dict:
    cid=arguments.get("case_id"); variant=arguments.get("variant"); f=arguments.get("fixture",{})
    if variant=="negative":
        return _ok(observed.get("rejected") is True and observed.get("reason")==_NEGATIVE.get(cid),"independent case-specific invalid-fixture rejection")
    if variant=="boundary":
        expected=_BOUNDARY.get(cid,{})
        return _ok(bool(expected) and observed.get("rejected") is False and all(observed.get(k)==v for k,v in expected.items()),"independent case-specific boundary recomputation")
    if observed.get("rejected") is not False:return _ok(False,"normal network/distributed operation must not be rejected")
    if cid=="MGL5-INF-0267":
        ids=f["packet_ids"]; dropped=set(f["drop_first_transmission"]); expected_retries=len(dropped) if f["retry_limit"]>=1 else 0
        return _ok(observed.get("sent_count")==len(ids) and observed.get("delivered_count")==len(ids) and observed.get("retransmission_count")==expected_retries and observed.get("policy_respected") is True,"independent TCP retransmission event accounting")
    if cid=="MGL5-INF-0268":
        rng=random.Random(f["seed"]); lost=sum(1 for _ in range(f["datagram_count"]) if rng.random()*100<f["loss_percent"]); rate=lost/f["datagram_count"]*100
        return _ok(observed.get("lost_count")==lost and observed.get("received_count")==f["datagram_count"]-lost and abs(observed.get("measured_loss_percent",-999)-rate)<1e-9 and observed.get("loss_rate_within_tolerance") is (abs(rate-f["loss_percent"])<=2.0),"independent seeded UDP loss replay")
    if cid=="MGL5-INF-0269":
        unique=set(f["packet_ids"]); duplicates=len(f["packet_ids"])-len(unique)
        return _ok(observed.get("duplicates_detected") is (duplicates>0) and observed.get("unique_count")==len(unique) and observed.get("duplicates_suppressed")== (duplicates if f["deduplicate"] else 0),"independent UDP duplicate-set accounting")
    if cid=="MGL5-INF-0270":
        mtu=f["path_mtu"]; sizes=[x["size"] for x in f["packets"]]
        delivered=sum(x<=mtu for x in sizes); fragmented=sum(x>mtu and not p["dont_fragment"] for x,p in zip(sizes,f["packets"])); rejected=sum(x>mtu and p["dont_fragment"] for x,p in zip(sizes,f["packets"]))
        return _ok((observed.get("delivered_count"),observed.get("fragmented_count"),observed.get("rejected_count"))==(delivered,fragmented,rejected),"independent MTU/DF outcome recomputation")
    if cid=="MGL5-INF-0271":
        mtu=f["path_mtu"]; delivered=[x for x in f["probe_sizes"] if x<=mtu]; failed=[x for x in f["probe_sizes"] if x>mtu]; expected=bool(f["icmp_blocked"] and failed and f["application_payload_size"]>mtu)
        return _ok(observed.get("largest_delivered")==max(delivered) and observed.get("pmtu_blackhole_detected") is expected,"independent PMTU black-hole inference")
    if cid=="MGL5-INF-0286":
        return _ok(observed.get("eof_received") is True and observed.get("read_channel_preserved") is True and observed.get("response_hex")==f["response"].encode().hex(),"independent half-close transcript verification")
    if cid=="MGL5-INF-0287":
        return _ok(observed.get("keepalive_enabled") is True and observed.get("effective_idle_seconds")==f["idle_seconds"] and observed.get("effective_interval_seconds")==f["interval_seconds"] and observed.get("effective_probe_count")==f["probe_count"],"independent TCP keepalive socket-option readback")
    if cid=="MGL5-INF-0288":
        return _ok(observed.get("total_distributed")==f["request_count"] and observed.get("request_count")==f["request_count"] and sum(observed.get("distribution",{}).values())==f["request_count"] and observed.get("all_healthy_backends_used") is True,"independent load-balancer request conservation")
    if cid=="MGL5-INF-0289":
        return _ok(observed.get("available") is True and observed.get("unhealthy_backend_routed") is False and observed.get("requests_to_unhealthy")==0,"independent unhealthy-backend exclusion")
    if cid=="MGL5-INF-0290":
        ready=all(f["dependencies"][x]=="UP" for x in f["critical_dependencies"])
        return _ok(observed.get("liveness") is (f["http_status"]==200) and observed.get("readiness") is ready and observed.get("route_allowed") is ready,"independent readiness dependency adjudication")
    if cid=="MGL5-INF-0291":
        lag=(f["leader_commit_index"]-f["replica_commit_index"])*f["seconds_per_index"]
        return _ok(observed.get("lag_seconds")==lag and observed.get("consistency_state")==("STALE" if lag>f["max_lag_seconds"] else "SYNCED"),"independent replication-lag calculation")
    if cid=="MGL5-INF-0292":
        largest=max(len(x) for x in f["partition_groups"]); partition=len(f["partition_groups"])>1; accepted=f["write_count"] if largest>=f["quorum"] else 0
        return _ok(observed.get("partition_detected") is partition and observed.get("accepted_writes")==accepted and observed.get("conflicting_writes") is False,"independent partition/quorum adjudication")
    if cid=="MGL5-INF-0293":
        split=len({x["node_id"] for x in f["leaders"]})>1
        return _ok(observed.get("split_brain_detected") is split and observed.get("writes_accepted") is (not split) and observed.get("leader_count")==len(f["leaders"]),"independent multi-leader conflict detection")
    if cid=="MGL5-INF-0294":
        alive=[x for x in f["nodes"] if x["alive"]]
        current=[x for x in alive if x["role"]=="leader"]
        if current: leader=current[0]["node_id"]; term=current[0]["term"]
        else:
            chosen=sorted(alive,key=lambda x:(-x["priority"],x["node_id"]))[0]; leader=chosen["node_id"]; term=max(x["term"] for x in f["nodes"])+1
        return _ok(observed.get("new_leader")==leader and observed.get("term")==term and observed.get("leader_count")==1,"independent leader-election and term verification")
    if cid=="MGL5-INF-0300":
        return _ok(observed.get("worker_failure_detected") is True and observed.get("completed_count")==len(f["tasks"]) and observed.get("trace_correlation_complete") is True and observed.get("recovered_tasks")>0,"independent distributed-task recovery and trace correlation")
    return _ok(False,"unrecognized D06 network case")
