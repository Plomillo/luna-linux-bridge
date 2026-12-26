{-# OPTIONS --safe --without-K #-}
module formal.crfu.GitHubLifecycleSafety where

open import Agda.Builtin.Bool using (Bool; true; false)
open import Agda.Builtin.Equality using (_≡_; refl)

-- Dispatch is admissible only when all locally verifiable prerequisites hold.
record DispatchPreflight : Set where
  constructor dispatchPreflight
  field
    authorizationValid : Bool
    checkpointDurable : Bool
    idempotencyKeyBound : Bool
    remoteAbsenceProven : Bool
open DispatchPreflight

dispatchGate : DispatchPreflight → Bool
dispatchGate (dispatchPreflight true true true true) = true
dispatchGate _ = false

dispatch-requires-authorization :
  (p : DispatchPreflight) → dispatchGate p ≡ true →
  authorizationValid p ≡ true
dispatch-requires-authorization (dispatchPreflight false c k r) ()
dispatch-requires-authorization (dispatchPreflight true false k r) ()
dispatch-requires-authorization (dispatchPreflight true true false r) ()
dispatch-requires-authorization (dispatchPreflight true true true false) ()
dispatch-requires-authorization (dispatchPreflight true true true true) refl = refl

dispatch-requires-durable-checkpoint :
  (p : DispatchPreflight) → dispatchGate p ≡ true →
  checkpointDurable p ≡ true
dispatch-requires-durable-checkpoint (dispatchPreflight false c k r) ()
dispatch-requires-durable-checkpoint (dispatchPreflight true false k r) ()
dispatch-requires-durable-checkpoint (dispatchPreflight true true false r) ()
dispatch-requires-durable-checkpoint (dispatchPreflight true true true false) ()
dispatch-requires-durable-checkpoint (dispatchPreflight true true true true) refl = refl

dispatch-requires-bound-idempotency-key :
  (p : DispatchPreflight) → dispatchGate p ≡ true →
  idempotencyKeyBound p ≡ true
dispatch-requires-bound-idempotency-key (dispatchPreflight false c k r) ()
dispatch-requires-bound-idempotency-key (dispatchPreflight true false k r) ()
dispatch-requires-bound-idempotency-key (dispatchPreflight true true false r) ()
dispatch-requires-bound-idempotency-key (dispatchPreflight true true true false) ()
dispatch-requires-bound-idempotency-key (dispatchPreflight true true true true) refl = refl

dispatch-requires-proven-remote-absence :
  (p : DispatchPreflight) → dispatchGate p ≡ true →
  remoteAbsenceProven p ≡ true
dispatch-requires-proven-remote-absence (dispatchPreflight false c k r) ()
dispatch-requires-proven-remote-absence (dispatchPreflight true false k r) ()
dispatch-requires-proven-remote-absence (dispatchPreflight true true false r) ()
dispatch-requires-proven-remote-absence (dispatchPreflight true true true false) ()
dispatch-requires-proven-remote-absence (dispatchPreflight true true true true) refl = refl

data RemoteState : Set where
  Prepared : RemoteState
  DispatchInFlight : RemoteState
  DispatchResponseLost : RemoteState
  ReconciliationRequired : RemoteState
  NoMatchWithinWindow : RemoteState
  MultipleRemoteMatches : RemoteState
  ExactlyOneRemoteMatch : RemoteState
  RateLimitElapsedAndAbsenceProven : RemoteState
  RemoteRunning : RemoteState
  RemoteSucceeded : RemoteState
  RemoteFailed : RemoteState

data Decision : Set where
  Dispatch : Decision
  Reconcile : Decision
  Wait : Decision
  Observe : Decision
  AcceptSuccess : Decision
  CloseFailure : Decision
  HoldManual : Decision

decision : RemoteState → DispatchPreflight → Decision
decision Prepared p with dispatchGate p
... | true = Dispatch
... | false = HoldManual
decision DispatchInFlight p = Reconcile
decision DispatchResponseLost p = Reconcile
decision ReconciliationRequired p = Reconcile
decision NoMatchWithinWindow p = Wait
decision MultipleRemoteMatches p = HoldManual
decision ExactlyOneRemoteMatch p = Observe
decision RateLimitElapsedAndAbsenceProven p with dispatchGate p
... | true = Dispatch
... | false = HoldManual
decision RemoteRunning p = Observe
decision RemoteSucceeded p = AcceptSuccess
decision RemoteFailed p = CloseFailure

uncertain-inflight-must-reconcile :
  (p : DispatchPreflight) → decision DispatchInFlight p ≡ Reconcile
uncertain-inflight-must-reconcile p = refl

lost-response-must-reconcile :
  (p : DispatchPreflight) → decision DispatchResponseLost p ≡ Reconcile
lost-response-must-reconcile p = refl

ambiguous-effect-must-reconcile :
  (p : DispatchPreflight) → decision ReconciliationRequired p ≡ Reconcile
ambiguous-effect-must-reconcile p = refl

no-visible-run-must-wait :
  (p : DispatchPreflight) → decision NoMatchWithinWindow p ≡ Wait
no-visible-run-must-wait p = refl

duplicate-remote-runs-must-hold :
  (p : DispatchPreflight) → decision MultipleRemoteMatches p ≡ HoldManual
duplicate-remote-runs-must-hold p = refl

single-remote-run-must-be-observed :
  (p : DispatchPreflight) → decision ExactlyOneRemoteMatch p ≡ Observe
single-remote-run-must-be-observed p = refl

data CompletionDecision : Set where
  CompleteMission : CompletionDecision
  HoldIncompleteRemoteEvidence : CompletionDecision

completionDecision : Bool → Bool → CompletionDecision
completionDecision true true = CompleteMission
completionDecision _ _ = HoldIncompleteRemoteEvidence

completion-requires-all-jobs-complete :
  completionDecision true false ≡ HoldIncompleteRemoteEvidence
completion-requires-all-jobs-complete = refl

completion-requires-all-jobs-successful :
  completionDecision false true ≡ HoldIncompleteRemoteEvidence
completion-requires-all-jobs-successful = refl

completion-rejects-missing-job-evidence :
  completionDecision false false ≡ HoldIncompleteRemoteEvidence
completion-rejects-missing-job-evidence = refl

data RecoveryEvidence : Set where
  recoveryEvidence : Bool → Bool → Bool → Bool → RecoveryEvidence

recoveryGate : RecoveryEvidence → Bool
recoveryGate (recoveryEvidence true true true true) = true
recoveryGate _ = false

recovery-requires-checkpoint-bytes :
  (i d j : Bool) → recoveryGate (recoveryEvidence false i d j) ≡ false
recovery-requires-checkpoint-bytes i d j = refl

recovery-requires-identity :
  (d j : Bool) → recoveryGate (recoveryEvidence true false d j) ≡ false
recovery-requires-identity d j = refl

recovery-requires-dependencies :
  (j : Bool) → recoveryGate (recoveryEvidence true true false j) ≡ false
recovery-requires-dependencies j = refl

recovery-requires-valid-journals :
  recoveryGate (recoveryEvidence true true true false) ≡ false
recovery-requires-valid-journals = refl
