"""CUSTOSZ V12 additive durable campaign runtime."""
__version__ = "12.0.0-candidate"
ARTIFACT_ID = "CUSTOSZV12"
from .campaign_runtime import (
    AcceptanceGate, AttemptRegistry, BoundedMissionScheduler, CampaignController,
    CheckpointSchema, ConditionDefinition, ConditionRegistry, FailureRegistry,
    IndependentValidationAdapter, RecoverySupervisor, StartupService,
)
__all__ = [
    "AcceptanceGate","AttemptRegistry","BoundedMissionScheduler","CampaignController",
    "CheckpointSchema","ConditionDefinition","ConditionRegistry","FailureRegistry",
    "IndependentValidationAdapter","RecoverySupervisor","StartupService",
]
