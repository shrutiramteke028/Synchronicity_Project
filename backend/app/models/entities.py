from datetime import datetime
from enum import Enum

from sqlalchemy import DateTime, Enum as SqlEnum, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class UserRole(str, Enum):
    ADMIN = 'ADMIN'
    MEMBER = 'MEMBER'


class JoinRequestStatus(str, Enum):
    PENDING = 'PENDING'
    APPROVED = 'APPROVED'
    REJECTED = 'REJECTED'


class User(Base):
    __tablename__ = 'users'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    home_timezone: Mapped[str] = mapped_column(String(64), nullable=False, default='UTC')
    current_timezone: Mapped[str] = mapped_column(String(64), nullable=False, default='UTC')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    last_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    families_created: Mapped[list['Family']] = relationship(back_populates='creator')
    memberships: Mapped[list['FamilyMember']] = relationship(back_populates='user')


class Family(Base):
    __tablename__ = 'families'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    creator_id: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    creator: Mapped[User] = relationship(back_populates='families_created')
    members: Mapped[list['FamilyMember']] = relationship(back_populates='family', cascade='all, delete-orphan')
    invitations: Mapped[list['Invitation']] = relationship(back_populates='family', cascade='all, delete-orphan')
    join_requests: Mapped[list['JoinRequest']] = relationship(back_populates='family', cascade='all, delete-orphan')


class FamilyMember(Base):
    __tablename__ = 'family_members'
    __table_args__ = (UniqueConstraint('family_id', 'user_id', name='uq_family_member'),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey('families.id'), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    role: Mapped[UserRole] = mapped_column(SqlEnum(UserRole, name='userrole'), nullable=False, default=UserRole.MEMBER)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    family: Mapped[Family] = relationship(back_populates='members')
    user: Mapped[User] = relationship(back_populates='memberships')


class Invitation(Base):
    __tablename__ = 'invitations'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey('families.id'), nullable=False)
    token: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    created_by: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    family: Mapped[Family] = relationship(back_populates='invitations')


class JoinRequest(Base):
    __tablename__ = 'join_requests'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    family_id: Mapped[int] = mapped_column(ForeignKey('families.id'), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), nullable=False)
    status: Mapped[JoinRequestStatus] = mapped_column(SqlEnum(JoinRequestStatus, name='joinrequeststatus'), nullable=False, default=JoinRequestStatus.PENDING)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    family: Mapped[Family] = relationship(back_populates='join_requests')
