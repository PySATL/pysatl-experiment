"""Run migrations on the caller's connection and transaction."""

from alembic import context


def run_migrations() -> None:
    """Use the provider connection, including its active PostgreSQL search path."""
    context.configure(connection=context.config.attributes["connection"])
    with context.begin_transaction():
        context.run_migrations()


run_migrations()
