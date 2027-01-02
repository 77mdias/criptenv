from sqlalchemy import Column, String, Integer, DateTime, ForeignKey, Index, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.database import Base
import uuid


class VaultBlob(Base):
    __tablename__ = "vault_blobs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id"), nullable=False, index=True)
    environment_id = Column(UUID(as_uuid=True), ForeignKey("environments.id"), nullable=False, index=True)
    key_id = Column(String(255), nullable=False)
    iv = Column(String, nullable=False)
    ciphertext = Column(String, nullable=False)
    auth_tag = Column(String, nullable=False)
    version = Column(Integer, nullable=False, default=1)
    checksum = Column(String(64), nullable=False)
    # How the variable reaches providers that tell readable config from write-only secrets (Vercel).
    # NULL: never chosen (rows from before 0016) — synced as before, never converted on the provider.
    kind = Column(String(16), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    project = relationship("Project", back_populates="vault_blobs")
    environment = relationship("Environment", back_populates="vault_blobs")


class SecretVersion(Base):
    """A value a secret had before, still encrypted with its environment's key. The server keeps the last
    few (services/secret_versions.py) and cannot read them, like the current ones."""
    __tablename__ = "secret_versions"
    __table_args__ = (Index("ix_secret_versions_environment_id_key_id", "environment_id", "key_id"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # CASCADE: history never outlives (nor blocks deleting) the environment and project it belongs to.
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    environment_id = Column(UUID(as_uuid=True), ForeignKey("environments.id", ondelete="CASCADE"), nullable=False)
    key_id = Column(String(255), nullable=False)
    iv = Column(String, nullable=False)
    ciphertext = Column(String, nullable=False)
    auth_tag = Column(String, nullable=False)
    version = Column(Integer, nullable=False)
    replaced_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # NULL: a CI token replaced it, or the account is gone.
    replaced_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
