"""Añade verificación de email y tokens de reserva pública.

Revision ID: 20261118_01
Revises: 20261114_02
Create Date: 2026-11-18

"""
from alembic import op
import sqlalchemy as sa


revision = "20261118_01"
down_revision = "20261114_02"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "verificacion_email",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("codigo_hmac", sa.String(length=64), nullable=True),
        sa.Column("codigo_expira_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "intentos_codigo",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column("solicitado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("hash_token_reserva", sa.String(length=64), nullable=True),
        sa.Column("token_expira_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("token_consumido_en", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "intentos_codigo BETWEEN 0 AND 5",
            name="ck_verificacion_email_intentos",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_verificacion_email_email"),
    )


def downgrade():
    op.drop_table("verificacion_email")
