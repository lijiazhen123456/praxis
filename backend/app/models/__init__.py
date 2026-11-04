from app.models import v0 as v0
from app.models.ai import AIDraftConfirmation as AIDraftConfirmation
from app.models.base import Base
from app.models.comments import apply_comments
from app.models.embedding import ChunkEmbedding as ChunkEmbedding
from app.models.embedding import EmbeddingRun as EmbeddingRun
from app.models.entities import Goal, Membership, Task, User, Workspace
from app.models.profile import UserProfile
from app.models.project import Project
from app.models.task_transition import TaskTransition

__all__ = [
    "Base",
    "Goal",
    "Membership",
    "Task",
    "User",
    "Workspace",
    "UserProfile",
    "Project",
    "TaskTransition",
]


apply_comments(Base.metadata)
