"""Tables SQLAlchemy du modèle générique.

Chaque table (sauf `parliament`) porte un `parliament_id` et le `source_id`,
l'identifiant d'origine dans la source. Le couple (parliament_id, source_id)
est unique : c'est la clé utilisée pour mettre à jour sans créer de doublons.
"""

from __future__ import annotations

import datetime as dt
import enum

from sqlalchemy import BigInteger, Boolean, Date, Enum, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class VotePosition(str, enum.Enum):
    FOR = "for"
    AGAINST = "against"
    ABSTENTION = "abstention"
    NOT_VOTING = "not_voting"


class LinkMethod(str, enum.Enum):
    """Comment un scrutin a été rattaché à son dossier législatif."""

    SOURCE = "source"  # référence publiée dans le scrutin
    SITTING = "seance"  # un seul dossier débattu dans la séance du scrutin
    SITTING_TITLE = "seance_titre"  # plusieurs dossiers dans la séance, départagés par le titre


class SubjectKind(str, enum.Enum):
    """Sur quoi porte un scrutin (déduit de son intitulé)."""

    AMENDMENT = "amendement"
    ARTICLE = "article"
    WHOLE = "ensemble"
    MOTION = "motion"
    OTHER = "autre"


class SpeechKind(str, enum.Enum):
    """Nature d'un paragraphe de compte rendu (déduite de son code d'origine)."""

    SPEECH = "speech"  # prise de parole (y compris celle du président de séance)
    INTERRUPTION = "interruption"  # exclamation lancée depuis les bancs
    VOTE_PROCEDURE = "vote_procedure"  # annonce de scrutin, sort d'un amendement…
    PROCEDURE = "procedure"  # ouverture, suspension, fin de séance…


def _str_enum(enum_class: type[enum.Enum]) -> Enum:
    """Enum stocké comme texte (valeurs lisibles en base, portable SQLite / PostgreSQL)."""
    return Enum(enum_class, native_enum=False, length=16, values_callable=lambda e: [m.value for m in e])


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
    # Auteur de la demande de scrutin public, tel que publié (« Président du groupe "…" »).
    requester: Mapped[str | None] = mapped_column(Text)
    result: Mapped[str | None] = mapped_column(Text)
    voters: Mapped[int | None] = mapped_column(Integer)
    expressed: Mapped[int | None] = mapped_column(Integer)
    required_majority: Mapped[int | None] = mapped_column(Integer)
    count_for: Mapped[int | None] = mapped_column(Integer)
    count_against: Mapped[int | None] = mapped_column(Integer)
    count_abstention: Mapped[int | None] = mapped_column(Integer)
    count_not_voting: Mapped[int | None] = mapped_column(Integer)
    subject_kind: Mapped[SubjectKind | None] = mapped_column(_str_enum(SubjectKind))
    dossier_id: Mapped[int | None] = mapped_column(ForeignKey("dossier.id"), index=True)
    dossier_step_id: Mapped[int | None] = mapped_column(ForeignKey("dossier_step.id"))
    dossier_link_method: Mapped[LinkMethod | None] = mapped_column(_str_enum(LinkMethod))
    sitting_id: Mapped[int | None] = mapped_column(ForeignKey("sitting.id"), index=True)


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
    position: Mapped[VotePosition] = mapped_column(_str_enum(VotePosition))
    # Mise au point : position que le député déclare après coup avoir voulu exprimer.
    # Le vote officiel (`position`) n'est pas modifié.
    intended_position: Mapped[VotePosition | None] = mapped_column(_str_enum(VotePosition), nullable=True)
    by_delegation: Mapped[bool] = mapped_column(Boolean, default=False)


class Dossier(Base):
    """Dossier législatif : un texte (ou une procédure) et tout son parcours."""

    __tablename__ = "dossier"
    __table_args__ = (_source_key("dossier"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    parliament_id: Mapped[int] = _parliament_fk()
    legislature_id: Mapped[int | None] = mapped_column(ForeignKey("legislature.id"), index=True)
    source_id: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(Text)
    procedure: Mapped[str | None] = mapped_column(Text)
    url_path: Mapped[str | None] = mapped_column(Text)
    last_step_code: Mapped[str | None] = mapped_column(Text)
    last_step_date: Mapped[dt.date | None] = mapped_column(Date)
    promulgation_date: Mapped[dt.date | None] = mapped_column(Date)


class Document(Base):
    """Document parlementaire : proposition ou projet de loi, rapport, avis, texte adopté…"""

    __tablename__ = "document"
    __table_args__ = (_source_key("document"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    parliament_id: Mapped[int] = _parliament_fk()
    dossier_id: Mapped[int | None] = mapped_column(ForeignKey("dossier.id"), index=True)
    legislature_id: Mapped[int | None] = mapped_column(ForeignKey("legislature.id"))
    source_id: Mapped[str] = mapped_column(String(64))
    type: Mapped[str | None] = mapped_column(Text)
    subtype: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(Text)
    short_title: Mapped[str | None] = mapped_column(Text)
    number: Mapped[str | None] = mapped_column(Text)
    deposit_date: Mapped[dt.date | None] = mapped_column(Date)


class DossierStep(Base):
    """Étape du parcours d'un dossier (arbre : lecture → commission → séance…)."""

    __tablename__ = "dossier_step"
    __table_args__ = (_source_key("dossier_step"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    parliament_id: Mapped[int] = _parliament_fk()
    dossier_id: Mapped[int] = mapped_column(ForeignKey("dossier.id"), index=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("dossier_step.id"), index=True)
    source_id: Mapped[str] = mapped_column(String(64))
    code: Mapped[str] = mapped_column(Text)
    label: Mapped[str | None] = mapped_column(Text)
    date: Mapped[dt.date | None] = mapped_column(Date)
    organ_source_id: Mapped[str | None] = mapped_column(Text)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("document.id"))


class DocumentAuthor(Base):
    """Auteur, rapporteur ou cosignataire d'un document."""

    __tablename__ = "document_author"
    __table_args__ = (_source_key("document_author"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    parliament_id: Mapped[int] = _parliament_fk()
    document_id: Mapped[int] = mapped_column(ForeignKey("document.id"), index=True)
    # Vide quand l'auteur n'est pas un député de la base (sénateur, ministre, ancien député…).
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id"), index=True)
    actor_source_id: Mapped[str] = mapped_column(String(64))
    role: Mapped[str] = mapped_column(Text)
    source_id: Mapped[str] = mapped_column(Text)


class Sitting(Base):
    """Séance publique, avec son compte rendu intégral."""

    __tablename__ = "sitting"
    __table_args__ = (_source_key("sitting"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    parliament_id: Mapped[int] = _parliament_fk()
    legislature_id: Mapped[int | None] = mapped_column(ForeignKey("legislature.id"), index=True)
    source_id: Mapped[str] = mapped_column(String(64))
    report_source_id: Mapped[str | None] = mapped_column(String(64))
    date: Mapped[dt.date | None] = mapped_column(Date, index=True)
    number: Mapped[int | None] = mapped_column(Integer)
    day_number: Mapped[int | None] = mapped_column(Integer)
    session_label: Mapped[str | None] = mapped_column(Text)
    president_name: Mapped[str | None] = mapped_column(Text)
    report_status: Mapped[str | None] = mapped_column(Text)


class AgendaItem(Base):
    """Point de l'ordre du jour d'une séance (arbre : texte → discussion générale → article…)."""

    __tablename__ = "agenda_item"
    __table_args__ = (_source_key("agenda_item"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    parliament_id: Mapped[int] = _parliament_fk()
    sitting_id: Mapped[int] = mapped_column(ForeignKey("sitting.id"), index=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("agenda_item.id"), index=True)
    source_id: Mapped[str] = mapped_column(String(128))
    position: Mapped[int | None] = mapped_column(Integer)
    level: Mapped[int | None] = mapped_column(Integer)
    code: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(Text)
    dossier_id: Mapped[int | None] = mapped_column(ForeignKey("dossier.id"), index=True)
    dossier_link_method: Mapped[LinkMethod | None] = mapped_column(_str_enum(LinkMethod))


class Speech(Base):
    """Paragraphe du compte rendu : intervention, interruption ou mention de procédure."""

    __tablename__ = "speech"
    __table_args__ = (_source_key("speech"),)

    # 64 bits sous PostgreSQL, comme individual_vote (upserts répétés sur ~350 000 lignes).
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    parliament_id: Mapped[int] = _parliament_fk()
    sitting_id: Mapped[int] = mapped_column(ForeignKey("sitting.id"), index=True)
    agenda_item_id: Mapped[int | None] = mapped_column(ForeignKey("agenda_item.id"), index=True)
    source_id: Mapped[str] = mapped_column(String(128))
    position: Mapped[int | None] = mapped_column(Integer)
    # Vide pour un orateur absent de la base (ministre non député, personnalité extérieure…).
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member.id"), index=True)
    speaker_source_id: Mapped[str | None] = mapped_column(String(64))
    speaker_name: Mapped[str | None] = mapped_column(Text)
    speaker_role: Mapped[str | None] = mapped_column(Text)
    group_id: Mapped[int | None] = mapped_column(ForeignKey("political_group.id"), index=True)
    presiding: Mapped[bool] = mapped_column(Boolean, default=False)
    kind: Mapped[SpeechKind] = mapped_column(_str_enum(SpeechKind))
    code: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    video_time_s: Mapped[float | None] = mapped_column(Float)
    article_ref: Mapped[str | None] = mapped_column(Text)
    amendment_ref: Mapped[str | None] = mapped_column(Text)
