from app.models import v0 as v0
from app.models.access import AuthSession as AuthSession
from app.models.access import Invitation as Invitation
from app.models.ai import AIDraftConfirmation as AIDraftConfirmation
from app.models.base import Base
from app.models.comments import apply_comments
from app.models.daily_summary import DailySummary as DailySummary
from app.models.embedding import ChunkEmbedding as ChunkEmbedding
from app.models.embedding import EmbeddingRun as EmbeddingRun
from app.models.entities import Goal, Membership, Task, User, Workspace
from app.models.generated_module import GeneratedModule as GeneratedModule
from app.models.learning import LearningPlan as LearningPlan
from app.models.learning import LearningSource as LearningSource
from app.models.profile import UserProfile
from app.models.project import Project
from app.models.recruitment import RecruitmentJob as RecruitmentJob
from app.models.recruitment import RecruitmentProfile as RecruitmentProfile
from app.models.recruitment import RecruitmentRefresh as RecruitmentRefresh
from app.models.search import SearchRun as SearchRun
from app.models.task_transition import TaskTransition
from app.models.travel import TravelState as TravelState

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
