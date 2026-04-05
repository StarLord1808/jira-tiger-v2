"""Jira progress reporting package."""

from .connection.jira_connection import JiraConnectionManager
from .crew import JiraProgressCrew

__version__ = "0.2.0"
__author__ = "Hugo Zanini"

__all__ = ["JiraConnectionManager", "JiraProgressCrew"]
