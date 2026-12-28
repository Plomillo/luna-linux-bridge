from pathlib import Path
import sys,pytest
RUNTIME=Path(__file__).resolve().parents[1]/'runtime'/'louksna-agent'; sys.path.insert(0,str(RUNTIME))
from tokenizer import TokenizerSuite,MultimodalPayloadBudgetRequired
from context_manager import ContextManager

@pytest.fixture(scope='module')
def suite(): return TokenizerSuite()

def test_c15_qwen3_omni_exact_vocab_and_vectors(suite):
    t=suite.qwen3
    assert t.vocab_size==151676
    assert t.count_text('')==0
    assert t.count_text('Hola, mundo.')==4
    assert t.count_text('¿Qué significa justificación por la fe?')==9
    assert t.count_text('你好，世界！')==4
    assert t.count_messages([{'role':'user','content':'Hola'}],add_generation_prompt=True)>0

def test_c15_qwen4_exact_vocab_and_chat_encoder(suite):
    t=suite.qwen4
    assert t.vocab_size==248320
    ids=t.encode_text('Hola, mundo.')
    assert len(ids)>0 and t.decode(ids)=='Hola, mundo.'
    assert t.count_text('def main():\n    return 42')==9
    assert t.count_messages([{'role':'user','content':'Hola'}],add_generation_prompt=True)==23
    assert t.count_messages([{'role':'user','content':'Hola'}],add_generation_prompt=True)>0

def test_c15_context_budget_rejects_without_silent_truncation(suite):
    cm=ContextManager(suite)
    plan=cm.plan_text('QWEN3_OMNI','Hola, mundo.',max_output_tokens=100,safety_margin_tokens=50)
    assert plan.fits and plan.status=='READY' and plan.truncation_applied is False and plan.remaining_tokens==131072-4-100-50
    over=cm.plan_text('QWEN4','x'*10000,max_output_tokens=1048576,safety_margin_tokens=1)
    assert not over.fits and over.status=='OVER_BUDGET' and over.truncation_applied is False

def test_c15_multimodal_payload_requires_processor_token_count(suite):
    messages=[{'role':'user','content':[{'type':'image','image':'fixture'}]}]
    with pytest.raises(MultimodalPayloadBudgetRequired): suite.qwen3.count_messages(messages)
    with pytest.raises(MultimodalPayloadBudgetRequired): suite.qwen4.count_messages(messages)
    assert suite.qwen3.count_messages(messages,multimodal_payload_tokens=512)>0
