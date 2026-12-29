"""Question difficulty values shared by the UI, storage and AI prompts."""
DIFFICULTIES = {
    "easy": ("初級", "基本的なサービスの選択と役割を問う。単一の要件、少数のサービス、明確な条件に限定する。"),
    "normal": ("中級", "実務的なシナリオで複数の要件を満たす設計を問い、サービス選定の理由やトレードオフを求める。"),
    "hard": ("上級", "複数の相反する制約を含む複雑なシナリオを提示し、信頼性、安全性、性能、コストなどの具体的なトレードオフと設計根拠を求める。対象スキルから逸脱しない。"),
}
# Advisory target bands (non-whitespace Japanese characters). Validation is
# deliberately more tolerant of natural variation and AWS service names.
QUESTION_LENGTHS = {
    "easy": (150, 270, 110, 400),
    "normal": (250, 420, 180, 600),
    "hard": (350, 600, 250, 850),
}
DEFAULT_DIFFICULTY = "normal"

def normalize_difficulty(value):
    return value if isinstance(value, str) and value in DIFFICULTIES else DEFAULT_DIFFICULTY

def difficulty_label(value):
    return DIFFICULTIES[value][0] if isinstance(value, str) and value in DIFFICULTIES else "未設定"
