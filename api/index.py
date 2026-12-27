"""Vercel WSGI entry point."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from src.web.app import create_app

app = create_app()
