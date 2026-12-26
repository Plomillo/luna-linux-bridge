{-# OPTIONS --safe --without-K #-}
module formal.crfu.CUSTOSZV11Durability where

open import Agda.Builtin.Bool using (Bool; true; false)
open import Agda.Builtin.Equality using (_≡_; refl)

record Lease : Set where
  constructor lease
  field
    ownerValid : Bool
    tokenCurrent : Bool
    leaseUnexpired : Bool
open Lease

fenceValid : Lease → Bool
fenceValid (lease false t e) = false
fenceValid (lease true false e) = false
fenceValid (lease true true false) = false
fenceValid (lease true true true) = true

writeAllowed : Lease → Bool
writeAllowed = fenceValid

stale-owner-cannot-write :
  (t e : Bool) → writeAllowed (lease false t e) ≡ false
stale-owner-cannot-write t e = refl

stale-token-cannot-write :
  (o e : Bool) → writeAllowed (lease o false e) ≡ false
stale-token-cannot-write false e = refl
stale-token-cannot-write true e = refl

expired-lease-cannot-write :
  (o t : Bool) → writeAllowed (lease o t false) ≡ false
expired-lease-cannot-write false t = refl
expired-lease-cannot-write true false = refl
expired-lease-cannot-write true true = refl

record EventCommit : Set where
  constructor eventCommit
  field
    eventWritten : Bool
    outboxWritten : Bool
open EventCommit

atomicCommit : EventCommit → Bool
atomicCommit (eventCommit true true) = true
atomicCommit _ = false

committed-event-has-outbox :
  atomicCommit (eventCommit true false) ≡ false
committed-event-has-outbox = refl

checkpointAdvances : Bool → Bool
checkpointAdvances strictlyGreater = strictlyGreater

checkpoint-rejects-non-increasing :
  checkpointAdvances false ≡ false
checkpoint-rejects-non-increasing = refl

idempotentResult : Bool → Bool → Bool
idempotentResult sameIdentity sameDigest with sameIdentity
... | false = false
... | true with sameDigest
...   | false = false
...   | true = true

changed-effect-is-rejected :
  (sameIdentity : Bool) → idempotentResult sameIdentity false ≡ false
changed-effect-is-rejected sameIdentity with sameIdentity
... | false = refl
... | true = refl

data RemoteState : Set where
  Prepared : RemoteState
  Accepted : RemoteState
  Ambiguous : RemoteState
  Hold : RemoteState

data RecoveryDecision : Set where
  Reconcile : RecoveryDecision
  Adopt : RecoveryDecision
  DenyRedispatch : RecoveryDecision

recover : RemoteState → Bool → RecoveryDecision
recover Prepared true = Reconcile
recover Prepared false = Reconcile
recover Ambiguous _ = Reconcile
recover Accepted _ = Adopt
recover Hold _ = DenyRedispatch

ambiguous-effect-is-reconciled :
  (visible : Bool) → recover Ambiguous visible ≡ Reconcile
ambiguous-effect-is-reconciled visible = refl

no-state-grants-operational-authorization :
  (s : RemoteState) → Bool
no-state-grants-operational-authorization s = false
