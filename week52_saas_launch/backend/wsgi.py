"""Production WSGI entrypoint for PulseFlow SaaS."""

from app import create_app

app = create_app()
