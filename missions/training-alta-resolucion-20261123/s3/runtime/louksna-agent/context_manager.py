#!/usr/bin/env python3
"""Exact token-budget planning; rejects overflow and never silently truncates."""
from __future__ import annotations
from dataclasses import dataclass,asdict
from tokenizer import TokenizerSuite

@dataclass(frozen=True)
class ContextPlan:
    model_id:str; input_tokens:int; output_reserve:int; safety_margin:int
    context_limit:int; remaining_tokens:int; fits:bool; status:str
    truncation_applied:bool=False; policy:str='REJECT'; tokenizer_version:str='MODEL_PINNED_EXACT'

class ContextManager:
    def __init__(self,suite=None): self.suite=suite or TokenizerSuite()
    def count_text(self,model,text): return self.suite.get(model).count_text(text)
    def count_messages(self,model,messages,**kwargs): return self.suite.get(model).count_messages(messages,**kwargs)
    def plan_text(self,model,text,max_output_tokens,safety_margin_tokens=0,policy='REJECT'):
        return self._plan(model,self.count_text(model,text),max_output_tokens,safety_margin_tokens,policy)
    def plan_messages(self,model,messages,max_output_tokens,safety_margin_tokens=0,policy='REJECT',**kwargs):
        return self._plan(model,self.count_messages(model,messages,**kwargs),max_output_tokens,safety_margin_tokens,policy)
    def _plan(self,model,input_tokens,max_output_tokens,safety_margin_tokens,policy):
        tok=self.suite.get(model); policy=str(policy).upper()
        if policy!='REJECT': raise ValueError('UNSUPPORTED_TRUNCATION_POLICY; explicit token-window truncation is not implemented')
        if not isinstance(max_output_tokens,int) or max_output_tokens<=0: raise ValueError('OUTPUT_RESERVE_MUST_BE_POSITIVE')
        if not isinstance(safety_margin_tokens,int) or safety_margin_tokens<0: raise ValueError('SAFETY_MARGIN_INVALID')
        remaining=tok.context_limit-input_tokens-max_output_tokens-safety_margin_tokens; fits=remaining>=0
        return ContextPlan(tok.model_id,input_tokens,max_output_tokens,safety_margin_tokens,tok.context_limit,remaining,fits,'READY' if fits else 'OVER_BUDGET',False,policy)
    @staticmethod
    def to_dict(plan): return asdict(plan)

__all__=['ContextManager','ContextPlan']
