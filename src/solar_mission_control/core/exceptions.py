"""Typed exception hierarchy for Solar Mission Control."""

from __future__ import annotations


class SMCError(Exception):
    """Base exception for all Solar Mission Control errors."""


class ConfigurationError(SMCError):
    """Invalid configuration file, environment override, or CLI setting."""


class TransportError(SMCError):
    """HTTP or network transport layer failure."""


class ProductValidationError(SMCError):
    """Upstream HTTP response succeeded but failed product schema validation."""


class StorageError(SMCError):
    """Database, migration, backup, or raw archive persistence failure."""


class MigrationError(StorageError):
    """Schema migration integrity or application failure."""


class ReplayError(SMCError):
    """Deterministic replay error (missing run, network violation, corrupt archive)."""


class NetworkDisabledError(ReplayError):
    """Raised when code attempts outbound network access during offline replay."""


class PublicationError(SMCError):
    """Atomic publication or artifact policy failure."""


class SecurityPolicyError(SMCError):
    """Path traversal, authentication, or private/published boundary violation."""


class AlertDeliveryError(SMCError):
    """Alert formatting or channel delivery error."""


class VerificationGateError(SMCError):
    """Model promotion attempted without satisfying verification criteria."""
