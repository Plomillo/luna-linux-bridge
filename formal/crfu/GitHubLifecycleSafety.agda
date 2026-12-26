module formal.crfu.GitHubLifecycleSafety where

open import Agda.Builtin.Bool using (Bool; true; false)
open import Agda.Builtin.Equality using (_≡_; refl)

data RemoteState : Set where
  Prepared : RemoteState
  DispatchInFlight : RemoteState
  DispatchResponseLost : RemoteState
  ReconciliationRequired : RemoteState
  RateLimitProvedAbsent : RemoteState
  ExactlyOneRunFound : RemoteState
  MultipleRunsFound : RemoteState
  RemoteSucceeded : RemoteState
  RemoteFailed : RemoteState

data Decision : Set where
  SendDispatch : Decision
  ReconcileRemote : Decision
  WaitForRateLimit : Decision
  AcceptSuccess : Decision
  CloseFailure : Decision
  HoldManual : Decision

decision : RemoteState → Decision
decision Prepared = SendDispatch
decision DispatchInFlight = ReconcileRemote
decision DispatchResponseLost = ReconcileRemote
decision ReconciliationRequired = ReconcileRemote
decision RateLimitProvedAbsent = SendDispatch
decision ExactlyOneRunFound = ReconcileRemote
decision MultipleRunsFound = HoldManual
decision RemoteSucceeded = AcceptSuccess
decision RemoteFailed = CloseFailure

uncertain-inflight-reconciles : decision DispatchInFlight ≡ ReconcileRemote
uncertain-inflight-reconciles = refl

uncertain-response-loss-reconciles : decision DispatchResponseLost ≡ ReconcileRemote
uncertain-response-loss-reconciles = refl

uncertain-no-blind-retry : decision ReconciliationRequired ≡ ReconcileRemote
uncertain-no-blind-retry = refl

duplicate-remote-match-holds : decision MultipleRunsFound ≡ HoldManual
duplicate-remote-match-holds = refl

single-match-requires-observation : decision ExactlyOneRunFound ≡ ReconcileRemote
single-match-requires-observation = refl
