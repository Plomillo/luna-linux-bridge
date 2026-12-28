#!/usr/bin/env python3
"""Exact model-specific tokenization for Qwen3-Omni and Qwen4; no heuristic counters."""
from __future__ import annotations
import importlib.util, json, os, sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
ASSETS=HERE/'tokenizer_assets'
# Keep third-party tokenizer wheels isolated from Debian's externally-managed Python.
_TOKENIZER_VENV=Path(os.environ.get('LOUKSNA_TOKENIZER_VENV',Path.home()/'.local/share/louksna/c15-tokenizer-venv')).expanduser()
for _site in sorted(_TOKENIZER_VENV.glob('lib/python*/site-packages')):
    if _site.is_dir() and str(_site) not in sys.path: sys.path.insert(0,str(_site))
from tokenizers import Tokenizer
import tiktoken
from tiktoken.load import load_tiktoken_bpe
QWEN3_REPO='Qwen/Qwen3-Omni-30B-A3B-Instruct'; QWEN3_REVISION='0e20e2b'
QWEN4_REPO='Qwen/Qwen4-35B-A3B'; QWEN4_REVISION='e4636e2'
QWEN3_CONTEXT=131072; QWEN4_CONTEXT=1048576

class TokenizerAssetError(RuntimeError): pass
class MultimodalPayloadBudgetRequired(ValueError): pass

def _load_qwen4_encoder():
    path=ASSETS/'qwen4/encoding_qwen4.py'; name='louksna_qwen4_encoding_reference'
    spec=importlib.util.spec_from_file_location(name,path)
    if spec is None or spec.loader is None: raise TokenizerAssetError('QWEN4_ENCODER_IMPORT_FAILED')
    module=importlib.util.module_from_spec(spec); sys.modules[name]=module; spec.loader.exec_module(module)
    return module.Qwen4ChatEncoder

class Qwen3OmniTokenizer:
    model_id='QWEN3_OMNI_30B_A3B'; context_limit=QWEN3_CONTEXT
    def __init__(self):
        self.config=json.loads((ASSETS/'qwen3-omni/tokenizer_config.json').read_text())
        self.tokenizer=Tokenizer.from_file(str(ASSETS/'qwen3-omni/tokenizer.json'))
        self.chat_template=json.loads((ASSETS/'qwen3-omni/chat_template.json').read_text())['chat_template']
        self.vocab_size=self.tokenizer.get_vocab_size(with_added_tokens=True)
        if self.vocab_size!=151676: raise TokenizerAssetError(f'QWEN3_VOCAB_MISMATCH:{self.vocab_size}')
    def encode_text(self,text):
        if not isinstance(text,str): raise TypeError('TEXT_MUST_BE_STR')
        return self.tokenizer.encode(text,add_special_tokens=False).ids
    def count_text(self,text): return len(self.encode_text(text))
    def render_messages(self,messages,tools=None,add_generation_prompt=True,enable_thinking=None):
        if not messages: raise ValueError('MESSAGES_EMPTY')
        try: from jinja2 import Environment, StrictUndefined
        except ImportError as exc: raise TokenizerAssetError('JINJA2_REQUIRED_FOR_QWEN3_CHAT_TEMPLATE') from exc
        env=Environment(undefined=StrictUndefined,autoescape=False,trim_blocks=True,lstrip_blocks=True)
        env.filters['tojson']=lambda value: json.dumps(value,ensure_ascii=False,separators=(',',':'))
        def raise_exception(message): raise ValueError(str(message))
        template=env.from_string(self.chat_template)
        return template.render(messages=messages,tools=tools or [],add_generation_prompt=add_generation_prompt,enable_thinking=enable_thinking,bos_token=self.config.get('bos_token'),eos_token=self.config.get('eos_token'),raise_exception=raise_exception)
    def count_messages(self,messages,tools=None,add_generation_prompt=True,enable_thinking=None,multimodal_payload_tokens=None):
        has_payload=any(isinstance(m.get('content'),list) and any((b.get('type') if isinstance(b,dict) else None) in {'image','audio','video'} for b in m['content']) for m in messages)
        if has_payload and multimodal_payload_tokens is None: raise MultimodalPayloadBudgetRequired('QWEN3_MULTIMODAL_PROCESSOR_TOKEN_COUNT_REQUIRED')
        if multimodal_payload_tokens is not None and (not isinstance(multimodal_payload_tokens,int) or multimodal_payload_tokens<0): raise ValueError('MULTIMODAL_PAYLOAD_TOKENS_INVALID')
        rendered=self.render_messages(messages,tools,add_generation_prompt,enable_thinking)
        return len(self.tokenizer.encode(rendered,add_special_tokens=False).ids)+(multimodal_payload_tokens or 0)

class Qwen4Tokenizer:
    model_id='QWEN4_35B_A3B_AD'; context_limit=QWEN4_CONTEXT
    PAT_STR=(r"(?i:'s|'t|'re|'ve|'m|'ll|'d)" r"|[^\r\n\p{L}\p{N}]?[\p{L}\p{M}]+" r"|\p{N}" r"| ?[^\s\p{L}\p{M}\p{N}]+[\r\n]*" r"|\s*[\r\n]+" r"|\s+(?!\S)" r"|\s+")
    RESERVED_SPECIAL_TOKENS=276
    def __init__(self):
        base=ASSETS/'qwen4'; self.config=json.loads((base/'tokenizer_config.json').read_text()); self.vocab_file=base/'tiktoken.model'
        ranks=load_tiktoken_bpe(str(self.vocab_file)); first_special=len(ranks); known={}
        for key,value in self.config.get('added_tokens_decoder',{}).items():
            known_special=value.get('content') if isinstance(value,dict) else str(value); known[int(key)]=known_special
        self.special_tokens={known.get(i,f'<|reserved_token_{i}|>'):i for i in range(first_special,first_special+self.RESERVED_SPECIAL_TOKENS)}
        self.model=tiktoken.Encoding(name='qwen4-tiktoken.model',pat_str=self.PAT_STR,mergeable_ranks=ranks,special_tokens=self.special_tokens)
        self.vocab_size=self.model.n_vocab
        if first_special!=248044 or self.vocab_size!=248320: raise TokenizerAssetError(f'QWEN4_VOCAB_MISMATCH:{first_special}:{self.vocab_size}')
        self.chat_encoder=_load_qwen4_encoder()(self)
    def tokenize_segment(self,text,*,allow_special=False):
        if not isinstance(text,str): raise TypeError('TEXT_MUST_BE_STR')
        return self.model.encode(text,allowed_special='all') if allow_special else self.model.encode(text,disallowed_special=())
    def decode(self,token_ids,**kwargs):
        values=[token_ids] if isinstance(token_ids,int) else list(token_ids)
        return self.model.decode(values)
    def encode_text(self,text): return self.tokenize_segment(text,allow_special=False)
    def count_text(self,text): return len(self.encode_text(text))
    def count_messages(self,messages,tools=None,add_generation_prompt=True,enable_thinking=None,reasoning_effort='high',preserve_thinking=True,multimodal_payload_tokens=None):
        has_payload=any(isinstance(m.get('content'),list) and any((b.get('type') if isinstance(b,dict) else None) in {'image','audio','video'} for b in m['content']) for m in messages)
        if has_payload and multimodal_payload_tokens is None: raise MultimodalPayloadBudgetRequired('QWEN4_MULTIMODAL_PROCESSOR_TOKEN_COUNT_REQUIRED')
        if multimodal_payload_tokens is not None and (not isinstance(multimodal_payload_tokens,int) or multimodal_payload_tokens<0): raise ValueError('MULTIMODAL_PAYLOAD_TOKENS_INVALID')
        ids=self.chat_encoder.render_tokens(messages,tools,add_generation_prompt=add_generation_prompt,enable_thinking=enable_thinking,reasoning_effort=reasoning_effort,preserve_thinking=preserve_thinking)
        return len(ids)+(multimodal_payload_tokens or 0)

class TokenizerSuite:
    def __init__(self): self.qwen3=Qwen3OmniTokenizer(); self.qwen4=Qwen4Tokenizer()
    def get(self,model):
        key=str(model).upper().replace('-','_')
        if key in {'QWEN3','QWEN3_OMNI','QWEN3_OMNI_30B_A3B','QWEN3_OMNI_30B_A3B_INSTRUCT'}: return self.qwen3
        if key in {'QWEN4','QWEN4_35B_A3B','QWEN4_35B_A3B_AD','QWEN4_35B_A3B_AD_IQ2_QUALITY'}: return self.qwen4
        raise KeyError('MODEL_TOKENIZER_NOT_REGISTERED:'+str(model))

__all__=['TokenizerSuite','Qwen3OmniTokenizer','Qwen4Tokenizer','TokenizerAssetError','MultimodalPayloadBudgetRequired','QWEN3_REPO','QWEN3_REVISION','QWEN4_REPO','QWEN4_REVISION']
