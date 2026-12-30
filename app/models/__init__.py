"""Exports all 15 CivicFix database entities for clean imports and metadata registration."""

from app.models.complaint import (
    Assignment,
    Complaint,
    ComplaintImage,
    Feedback,
    StatusHistory,
    Upvote,
)
from app.models.core import Category, Department, User, Ward, Worker
from app.models.operations import Escalation, Notification, Resource, ResourceAllocation

__all__ = [
    "User",
    "Complaint",
    "Category",
    "Department",
    "Worker",
    "Ward",
    "Assignment",
    "ComplaintImage",
    "StatusHistory",
    "Upvote",
    "Feedback",
    "Notification",
    "Escalation",
    "Resource",
    "ResourceAllocation",
]
