"""External service connectors for ARIA.

Connectors use server-side credentials only. Never bundle tokens in client apps.
"""
from aria.connectors.github import GitHubConnector
from aria.connectors.google import GoogleWorkspaceConnector
from aria.connectors.microsoft import MicrosoftGraphConnector

__all__ = [
    "GitHubConnector",
    "GoogleWorkspaceConnector",
    "MicrosoftGraphConnector",
]
