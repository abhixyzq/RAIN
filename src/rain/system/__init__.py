"""System intelligence: hardware, dependencies, and capability registry."""

from rain.system.capabilities import (
    CapabilityReport,
    CapabilityStatus,
    FeatureCapability,
    evaluate_capabilities,
)
from rain.system.dependencies import DependencyReport, DependencyStatus, inspect_dependencies
from rain.system.hardware import HardwareSnapshot, detect_hardware

__all__ = [
    "CapabilityReport",
    "CapabilityStatus",
    "DependencyReport",
    "DependencyStatus",
    "FeatureCapability",
    "HardwareSnapshot",
    "detect_hardware",
    "evaluate_capabilities",
    "inspect_dependencies",
]
