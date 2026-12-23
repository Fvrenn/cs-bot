"""Commandes d'administration.

python -m cs_bot_api.cli reset-password moi@example.com
"""

import argparse
import asyncio
import getpass
import sys

from sqlalchemy import select

from cs_bot_api.auth import hash_password
from cs_bot_api.db import get_sessionmaker
from cs_bot_api.models import User


async def reset_password(email: str, password: str) -> bool:
    async with get_sessionmaker()() as session:
        user = await session.scalar(select(User).where(User.email == email.lower()))
        if user is None:
            return False
        user.password_hash = hash_password(password)
        await session.commit()
        return True


def main() -> None:
    parser = argparse.ArgumentParser(prog="cs_bot_api.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    reset = commands.add_parser("reset-password", help="Réinitialise le mot de passe d'un compte")
    reset.add_argument("email")
    args = parser.parse_args()

    password = getpass.getpass("Nouveau mot de passe (8 caractères minimum) : ")
    if len(password) < 8:
        sys.exit("Mot de passe trop court.")
    if not asyncio.run(reset_password(args.email, password)):
        sys.exit(f"Aucun compte pour {args.email}.")
    print("Mot de passe changé.")


if __name__ == "__main__":
    main()
