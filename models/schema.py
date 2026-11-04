"""Tables SQLAlchemy du modèle générique.

Chaque table (sauf `parliament`) porte un `parliament_id` et le `source_id`,
l'identifiant d'origine dans la source. Le couple (parliament_id, source_id)
est unique : c'est la clé utilisée pour mettre à jour sans créer de doublons.
"""

from __future__ import annotations

import datetime as dt
import enum

from sqlalchemy import BigInteger, Boolean, Date, Enum, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class VotePosition(str, enum.Enum):
    FOR = "for"
    AGAINST = "against"
    ABSTENTION = "abstention"
    NOT_VOTING = "not_voting"


def _source_key(table: str) -> UniqueConstraint:
    return UniqueConstraint("parliament_id", "source_id", name=f"uq_{table}_source")


def _parliament_fk() -> Mapped[int]:
    return mapped_column(ForeignKey("parliament.id"), index=True)


class Parliament(Base):
    __tablename__ = "parliament"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(Text)
    country_code: Mapped[str | None] = mapped_column(String(2))
    chamber: Mapped[str | None] = mapped_column(String(32))


class Legislature(Base):
    __tablename__ = "legislature"
    __table_args__ = (_source_key("legislature"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    parliament_id: Mapped[int] = _parliament_fk()
    source_id: Mapped[str] = mapped_column(String(64))
    number: Mapped[int | None] = mapped_column(Integer)
    start_date: Mapped[dt.date | None] = mapped_column(Date)
    end_date: Mapped[dt.date | None] = mapped_column(Date)


class Member(Base):
    __tablename__ = "member"
    __table_args__ = (_source_key("member"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    parliament_id: Mapped[int] = _parliament_fk()
    source_id: Mapped[str] = mapped_column(String(64))
    civility: Mapped[str | None] = mapped_column(Text)
    first_name: Mapped[str] = mapped_column(Text)
    last_name: Mapped[str] = mapped_column(Text)
    birth_date: Mapped[dt.date | None] = mapped_column(Date)


class Mandate(Base):
    __tablename__ = "mandate"
    __table_args__ = (_source_key("mandate"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    parliament_id: Mapped[int] = _parliament_fk()
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id"), index=True)
    legislature_id: Mapped[int] = mapped_column(ForeignKey("legislature.id"), index=True)
    source_id: Mapped[str] = mapped_column(String(64))
    start_date: Mapped[dt.date | None] = mapped_column(Date)
    end_date: Mapped[dt.date | None] = mapped_column(Date)
    end_reason: Mapped[str | None] = mapped_column(Text)
    constituency: Mapped[str | None] = mapped_column(Text)


class PoliticalGroup(Base):
    __tablename__ = "political_group"
    __table_args__ = (_source_key("political_group"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    parliament_id: Mapped[int] = _parliament_fk()
    legislature_id: Mapped[int] = mapped_column(ForeignKey("legislature.id"), index=True)
    source_id: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(Text)
    short_name: Mapped[str | None] = mapped_column(Text)
    color: Mapped[str | None] = mapped_column(Text)
    start_date: Mapped[dt.date | None] = mapped_column(Date)
    end_date: Mapped[dt.date | None] = mapped_column(Date)


class Membership(Base):
    __tablename__ = "membership"
    __table_args__ = (_source_key("membership"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    parliament_id: Mapped[int] = _parliament_fk()
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id"), index=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("political_group.id"), index=True)
    source_id: Mapped[str] = mapped_column(String(64))
    role: Mapped[str | None] = mapped_column(Text)
    start_date: Mapped[dt.date | None] = mapped_column(Date)
    end_date: Mapped[dt.date | None] = mapped_column(Date)


class VoteEvent(Base):
    __tablename__ = "vote_event"
    __table_args__ = (_source_key("vote_event"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    parliament_id: Mapped[int] = _parliament_fk()
    legislature_id: Mapped[int] = mapped_column(ForeignKey("legislature.id"), index=True)
    source_id: Mapped[str] = mapped_column(String(64))
    number: Mapped[int | None] = mapped_column(Integer)
    date: Mapped[dt.date | None] = mapped_column(Date, index=True)
    title: Mapped[str] = mapped_column(Text)
    vote_type: Mapped[str | None] = mapped_column(Text)
    result: Mapped[str | None] = mapped_column(Text)
    voters: Mapped[int | None] = mapped_column(Integer)
    expressed: Mapped[int | None] = mapped_column(Integer)
    required_majority: Mapped[int | None] = mapped_column(Integer)
    count_for: Mapped[int | None] = mapped_column(Integer)
    count_against: Mapped[int | None] = mapped_column(Integer)
    count_abstention: Mapped[int | None] = mapped_column(Integer)
    count_not_voting: Mapped[int | None] = mapped_column(Integer)


class IndividualVote(Base):
    __tablename__ = "individual_vote"
    __table_args__ = (
        _source_key("individual_vote"),
        UniqueConstraint("vote_event_id", "member_id", name="uq_individual_vote_event_member"),
    )

    # 64 bits sous PostgreSQL : chaque upsert y consomme une valeur de séquence, même sans insertion.
    # (SQLite n'auto-incrémente qu'une clé INTEGER, d'où la variante.)
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    parliament_id: Mapped[int] = _parliament_fk()
    vote_event_id: Mapped[int] = mapped_column(ForeignKey("vote_event.id"))
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id"), index=True)
    group_id: Mapped[int | None] = mapped_column(ForeignKey("political_group.id"), index=True)
    source_id: Mapped[str] = mapped_column(Text)
    position: Mapped[VotePosition] = mapped_column(
        Enum(VotePosition, native_enum=False, length=16, values_callable=lambda e: [m.value for m in e])
    )
    by_delegation: Mapped[bool] = mapped_column(Boolean, default=False)
