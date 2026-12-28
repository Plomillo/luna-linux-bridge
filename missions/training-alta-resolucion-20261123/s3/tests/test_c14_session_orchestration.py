from pathlib import Path
import sys
RUNTIME=Path(__file__).resolve().parents[1]/"runtime"/"louksna-agent"
sys.path.insert(0,str(RUNTIME))
from session_manager import SessionManager
from task_router import TaskRouter,MAX_CONCURRENT_INTENSIVE
from custoszv12.campaign_runtime import DurableMissionStore,CampaignController
from c05_v12_campaign import load_sources

def _controller(path):
    _,_,_,_,program_sha,registry=load_sources()
    store=DurableMissionStore(path)
    return CampaignController.bootstrap(store,'C14_TEST_CAMPAIGN','C14_TEST_MISSION','c14-test-owner',registry,program_sha256=program_sha,lease_seconds=3600)

def test_c14_persistent_isolated_chat_voice_sessions(tmp_path):
    db=tmp_path/'sessions.sqlite3'; sm=SessionManager(db)
    chat=sm.create_session('CHAT',{'channel':'text'}); voice=sm.create_session('VOICE',{'channel':'audio'})
    sm.append_message(chat['session_id'],'user','mensaje chat')
    sm.append_message(voice['session_id'],'user','mensaje voz')
    sm2=SessionManager(db)
    assert sm2.get_session(chat['session_id'])['messages'][0]['content']=='mensaje chat'
    assert sm2.get_session(voice['session_id'])['messages'][0]['content']=='mensaje voz'
    assert chat['session_id']!=voice['session_id'] and chat['identity']==voice['identity']=='LUNA'
    sm2.close_session(voice['session_id'])
    assert sm2.reconnect_session(voice['session_id'])['status']=='ACTIVE'
    assert sm2.snapshot()['active_count']==2

def test_c14_v12_two_slots_pause_resume_and_voice_task_decoupling(tmp_path):
    sm=SessionManager(tmp_path/'sessions.sqlite3'); controller=_controller(tmp_path/'v12.sqlite3'); router=TaskRouter(controller,sm)
    hashes=['a'*64,'b'*64,'c'*64]; ids=[]
    for i,h in enumerate(hashes):
        session=sm.create_session('TASK',{'task_index':i})
        tid=router.enqueue_task(f'plan-{i}',h,'INTENSIVE',session['session_id']); router.approve_task(tid,'user-approved',h); ids.append((tid,session['session_id'],h))
    first=router.claim_next(); second=router.claim_next(); assert first and second and router.claim_next() is None
    assert router.snapshot()['active_intensive']==MAX_CONCURRENT_INTENSIVE==2
    voice=sm.create_session('VOICE',{'during_task':True}); sm.link_task(voice['session_id'],first['task_id'])
    sm.close_session(voice['session_id'])
    assert next(x for x in router.snapshot()['tasks'] if x['task_id']==first['task_id'])['state']=='ACTIVE'
    router.pause_task(first['task_id']); third=router.claim_next(); assert third and third['task_id']==ids[2][0]
    resumed=router.resume_task(first['task_id'],'user-approved',ids[0][2]); assert resumed['requires_reapproval']
    router.approve_task(first['task_id'],'user-approved',ids[0][2]); router.finish_task(second['task_id'],'COMPLETED')
    reclaimed=router.claim_next(); assert reclaimed and reclaimed['task_id']==first['task_id']
    router.cancel_task(third['task_id'],'user-approved')
    assert router.snapshot()['active_intensive']<=2
