"""验证引擎对外接口。"""

from verifier.ground_truth import build_ground_truth, resolve_scope
from verifier.reward import AnswerFormatError, compute_reward, explain

__all__ = ["compute_reward", "explain", "build_ground_truth", "resolve_scope", "AnswerFormatError"]
