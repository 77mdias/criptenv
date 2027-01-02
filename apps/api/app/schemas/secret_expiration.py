"""Secret Expiration Schemas for M3.5 Secret Alerts

Pydantic schemas for secret expiration, rotation, and notification management.
"""

from datetime import datetime
from typing import Optional, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.services.alert_payload import AlertPayload


class ExpirationCreate(BaseModel):
    """Schema for creating a secret expiration record."""
    
    secret_key: str = Field(..., description="The secret key identifier", min_length=1, max_length=255)
    expires_at: datetime = Field(..., description="Expiration date and time")
    rotation_policy: Literal["manual", "notify", "auto"] = Field(
        default="notify",
        description="manual (alert when it expires), notify (alert before), auto (`criptenv ci rotate` replaces the value when it expires)"
    )
    notify_days_before: Optional[int] = Field(
        default=None,
        ge=1,
        le=365,
        description="Days before expiration to send notification"
    )
    
    @field_validator('expires_at')
    @classmethod
    def validate_expires_at(cls, v: datetime) -> datetime:
        """Ensure expires_at is in the future."""
        from datetime import timezone
        if v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        return v


class ExpirationUpdate(BaseModel):
    """Schema for updating a secret expiration record."""
    
    expires_at: Optional[datetime] = Field(None, description="New expiration date")
    rotation_policy: Optional[Literal["manual", "notify", "auto"]] = Field(None, description="New rotation policy")
    notify_days_before: Optional[int] = Field(None, ge=1, le=365, description="New notify days")


class ExpirationResponse(BaseModel):
    """Schema for secret expiration response."""
    
    id: UUID
    secret_key: str
    expires_at: datetime
    rotation_policy: str
    notify_days_before: int
    rotation_days: Optional[int] = Field(None, description="Policy auto: days each new value lasts")
    last_notified_at: Optional[datetime] = None
    rotated_at: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None  # column is onupdate-only: NULL until first update
    project_id: UUID
    environment_id: UUID
    
    # Computed fields (optional - can be computed from expires_at)
    is_expired: Optional[bool] = Field(None, description="Whether the secret has expired")
    days_until_expiration: Optional[int] = Field(None, description="Days until expiration")
    
    class Config:
        from_attributes = True


class ExpirationListResponse(BaseModel):
    """Schema for listing expirations with pagination."""
    
    items: list[ExpirationResponse]
    total: int
    page: int = 1
    page_size: int = 50


class RotationRequest(BaseModel):
    """Schema for rotating a secret."""
    
    new_value: str = Field(..., description="New encrypted secret value")
    iv: str = Field(..., description="Initialization vector (base64)")
    auth_tag: str = Field(..., description="Authentication tag (base64)")
    reason: Optional[str] = Field(None, max_length=500, description="Reason for rotation")
    expected_version: Optional[int] = Field(
        None,
        description=(
            "Vault version the client based the rotation on (optimistic "
            "concurrency). A 409 is returned when the vault changed since."
        ),
    )
    vault_proof: Optional[str] = Field(None, description="Proof of the vault password. Required from a CI session.")


class RotationResponse(BaseModel):
    """Schema for rotation operation response."""
    
    rotation_id: UUID
    secret_key: str = Field(..., description="The secret key that was rotated")
    rotated_at: datetime
    new_version: int
    previous_version: Optional[int] = Field(None, description="Previous version before rotation")


class RotationStatus(BaseModel):
    """Schema for rotation status of a secret."""
    
    secret_key: str
    current_version: int
    expires_at: Optional[datetime] = None
    rotation_policy: str
    rotated_at: Optional[datetime] = None
    last_notified_at: Optional[datetime] = None
    is_expired: bool = False
    days_until_expiration: Optional[int] = None
    needs_rotation: bool = False


class RotationHistoryItem(BaseModel):
    """Schema for a single rotation history entry."""
    
    id: UUID
    secret_key: str
    previous_version: Optional[int]
    new_version: int
    rotated_by: Optional[UUID]
    # None when a CI token rotated it or the account is gone.
    rotated_by_name: Optional[str] = None
    rotated_at: datetime
    reason: Optional[str]
    
    class Config:
        from_attributes = True


class RotationHistoryResponse(BaseModel):
    """Schema for rotation history list."""
    
    items: list[RotationHistoryItem]
    total: int


class SecretVersionItem(BaseModel):
    """A previous value, without the value: what happened to it and when."""

    id: UUID
    version: int
    replaced_at: datetime
    # None when a CI token replaced it or the account is gone.
    replaced_by_name: Optional[str] = None


class SecretVersionListResponse(BaseModel):
    """Newest first."""

    items: list[SecretVersionItem]
    # How many the server keeps per secret; older ones are dropped.
    keep: int


class SecretVersionBlob(SecretVersionItem):
    """One previous value, encrypted with its environment's key like the current one."""

    iv: str
    ciphertext: str
    auth_tag: str


# Keep the established import path while maintaining one payload contract.
ExpirationAlert = AlertPayload
