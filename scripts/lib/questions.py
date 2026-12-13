"""Question bank (prompts/questions.json), the ask rule, and answer application.

Ask rule: a question is asked only if
  1. its config_path is unset / null / "ask"  (questions without config_path rely on ask_when alone), and
  2. its `ask_when` condition holds, and
  3. the ask_mode permits it (minimal: blocking only; normal: level minimal|normal; thorough: all), and
  4. the autonomy mode wants a human for it (guided: all; batch: blocking only; express: blocking without
     a usable default only). Everything else gets its recommended default, applied and logged.
A per-stage budget (preferences.max_questions_per_stage) caps the asked list; overflow non-blocking
questions fall back to defaults.

Condition language for `ask_when` (safe subset of Python, evaluated with ast):
    config_path is null            brief.video_type == 'tutorial'
    facts.mixed_fps and output.fps_policy == 'ask_if_mixed'
    stages.transcribe.diarize == true and not env.HF_TOKEN
    brief.video_type in ['talking_head', 'tutorial']
Names: `config_path` (this question's value), dotted project paths, `facts.*` (manifest facts),
`global.*` (global preferences), `env.NAME` (true if the env var is set). `null/true/false` are accepted.
"""
from __future__ import annotations

import ast
import os
import re
from pathlib import Path
from typing import Any

from . import config as C
from . import io_atomic
from .schemas import Question

_MISSING = object()


# --------------------------------------------------------------------------- loading
def load_bank(root: Path) -> list[Question]:
    data = io_atomic.read_json(C.Paths(root).prompts / "questions.json", default={"questions": []})
    items = data["questions"] if isinstance(data, dict) else data
    return [Question.model_validate(q) for q in items]


def by_id(root: Path) -> dict[str, Question]:
    return {q.id: q for q in load_bank(root)}


def facts(root: Path) -> dict:
    m = io_atomic.read_json(C.Paths(root).manifest, default={}) or {}
    return m.get("facts", {})


# --------------------------------------------------------------------------- condition eval
_ALLOWED = (ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.Compare, ast.Eq,
            ast.NotEq, ast.In, ast.NotIn, ast.Is, ast.IsNot, ast.Gt, ast.GtE, ast.Lt, ast.LtE,
            ast.Name, ast.Attribute, ast.Constant, ast.List, ast.Tuple, ast.Load, ast.Call)


def _dotted(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value)
        return f"{base}.{node.attr}" if base else None
    return None


class _Ctx:
    def __init__(self, cfg: dict, facts_: dict, q: Question | None):
        self.cfg, self.facts, self.q = cfg, facts_, q
        self._global: dict | None = None

    def lookup(self, name: str) -> Any:
        if name == "config_path":
            return C.get(self.cfg, self.q.config_path) if self.q and self.q.config_path else None
        if name in ("None", "null"):
            return None
        if name in ("True", "true"):
            return True
        if name in ("False", "false"):
            return False
        head, _, rest = name.partition(".")
        if head == "facts":
            return C.get(self.facts, rest) if rest else self.facts
        if head == "env":
            return bool(os.environ.get(rest))
        if head == "global":
            if self._global is None:
                self._global = C.load_global()
            return C.get(self._global, rest)
        return C.get(self.cfg, name)


def evaluate(expr: str, cfg: dict, facts_: dict | None = None, q: Question | None = None) -> bool:
    if not expr or expr.strip() in ("always", "true"):
        return True
    src = re.sub(r"\bis\s+not\s+null\b", "is not None", expr)
    src = re.sub(r"\bis\s+null\b", "is None", src)
    tree = ast.parse(src, mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED):
            raise ValueError(f"unsupported syntax in ask_when: {expr!r} ({type(node).__name__})")
    ctx = _Ctx(cfg, facts_ or {}, q)

    def ev(n: ast.AST) -> Any:
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, (ast.List, ast.Tuple)):
            return [ev(e) for e in n.elts]
        if isinstance(n, (ast.Name, ast.Attribute)):
            return ctx.lookup(_dotted(n) or "")
        if isinstance(n, ast.UnaryOp):
            return not ev(n.operand)
        if isinstance(n, ast.BoolOp):
            vals = (ev(v) for v in n.values)
            return all(vals) if isinstance(n.op, ast.And) else any(vals)
        if isinstance(n, ast.Call):  # len(x) only
            if isinstance(n.func, ast.Name) and n.func.id == "len" and len(n.args) == 1:
                v = ev(n.args[0])
                return len(v) if v is not None else 0
            raise ValueError("only len() calls are allowed")
        if isinstance(n, ast.Compare):
            left = ev(n.left)
            for op, comp in zip(n.ops, n.comparators):
                right = ev(comp)
                try:
                    ok = {ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b,
                          ast.In: lambda a, b: a in (b or []), ast.NotIn: lambda a, b: a not in (b or []),
                          ast.Is: lambda a, b: a is b, ast.IsNot: lambda a, b: a is not b,
                          ast.Gt: lambda a, b: a > b, ast.GtE: lambda a, b: a >= b,
                          ast.Lt: lambda a, b: a < b, ast.LtE: lambda a, b: a <= b}[type(op)](left, right)
                except TypeError:
                    ok = False
                if not ok:
                    return False
                left = right
            return True
        raise ValueError(f"unsupported node {type(n).__name__}")

    return bool(ev(tree))


# --------------------------------------------------------------------------- defaults
def default_sets(q: Question) -> dict[str, Any] | None:
    """Config writes that the recommended default implies, or None if there is no usable default."""
    if q.options and q.recommended is not None and 0 <= q.recommended < len(q.options):
        sets = dict(q.options[q.recommended].sets)
        if not sets and q.config_path:
            sets = {q.config_path: q.options[q.recommended].label}
        return sets
    if q.default is not None and q.config_path:
        return {q.config_path: q.default}
    return None


def is_open(q: Question, cfg: dict, facts_: dict) -> bool:
    if q.config_path and not C.is_unanswered(C.get(cfg, q.config_path)):
        return False
    try:
        return evaluate(q.ask_when, cfg, facts_, q)
    except Exception:
        return False


def _mode_permits(q: Question, ask_mode: str) -> bool:
    if q.blocking:
        return True
    if ask_mode == "minimal":
        return False
    if ask_mode == "normal":
        return q.level in ("minimal", "normal")
    return True


# --------------------------------------------------------------------------- plan
def plan(root: Path, stage: str, cfg: dict | None = None) -> dict:
    """Decide which questions of `stage` to ask and which to auto-answer.

    Returns {"stage", "ask": [question dicts], "auto": [{"id", "sets", "source"}], "blocking_open": n}.
    Nothing is written here; call apply_auto() for the auto list.
    """
    cfg = cfg or C.load_project(root)
    f = facts(root)
    prefs = cfg.get("preferences", {})
    autonomy = prefs.get("autonomy") or "guided"
    ask_mode = prefs.get("ask_mode") or "normal"
    budget = int(prefs.get("max_questions_per_stage", 6) or 6)
    glob = C.load_global()

    ask, auto = [], []
    for q in load_bank(root):
        if q.stage != stage or not is_open(q, cfg, f):
            continue
        # a remembered global answer wins over asking
        if q.config_path and q.remember_scope == "global" and not C.is_unanswered(C.get(glob, q.config_path)):
            auto.append({"id": q.id, "sets": {q.config_path: C.get(glob, q.config_path)}, "source": "global"})
            continue
        d = default_sets(q)
        want_human = _mode_permits(q, ask_mode)
        if autonomy == "batch" and not q.blocking:
            want_human = False
        if autonomy == "express" and d is not None:
            want_human = False
        if want_human or d is None and q.blocking:
            ask.append(q)
        elif d is not None:
            auto.append({"id": q.id, "sets": d, "source": f"default ({autonomy}/{ask_mode})"})
        # non-blocking, no default, not asked: left unset; the stage uses its built-in fallback

    # budget: keep blocking first, overflow non-blocking -> defaults
    ask.sort(key=lambda q: (not q.blocking,))
    if len(ask) > budget:
        keep, overflow = ask[:budget], ask[budget:]
        ask = [q for q in keep] + [q for q in overflow if q.blocking]
        for q in overflow:
            d = default_sets(q)
            if not q.blocking and d is not None:
                auto.append({"id": q.id, "sets": d, "source": "default (question budget)"})

    out_ask = []
    for q in ask:
        qd = q.model_dump(mode="json", exclude_none=True)
        qd["text"] = render_text(q.text, cfg, f)
        qd["current"] = C.get(cfg, q.config_path) if q.config_path else None
        out_ask.append(qd)
    return {"stage": stage, "autonomy": autonomy, "ask_mode": ask_mode, "ask": out_ask, "auto": auto,
            "blocking_open": sum(1 for q in ask if q.blocking)}


def apply_sets(root: Path, sets: dict[str, Any]) -> None:
    cfg = C.load_project(root)
    for path, value in sets.items():
        C.set_(cfg, path, value)
    C.save_project(root, cfg)


def apply_auto(root: Path, auto: list[dict]) -> None:
    merged: dict[str, Any] = {}
    for a in auto:
        merged.update(a["sets"])
    if merged:
        apply_sets(root, merged)


def render_text(text: str, cfg: dict, facts_: dict) -> str:
    """Fill {facts.x} / {brief.y} placeholders in question text."""
    ctx = _Ctx(cfg, facts_, None)

    def sub(m: re.Match) -> str:
        v = ctx.lookup(m.group(1))
        if isinstance(v, (list, dict)):
            import json
            return json.dumps(v, ensure_ascii=False)
        return "?" if v is None else str(v)

    return re.sub(r"\{([a-zA-Z_][\w.]*)\}", sub, text)


def target_path(q: Question) -> str | None:
    return q.config_path or getattr(q, "answer_path", None)


def resolve_answer(q: Question, answer: Any) -> tuple[dict[str, Any], list[str]]:
    """Turn a human answer into config writes + follow-up question ids.

    answer may be: option index (int or digit string), option label (case-insensitive prefix ok),
    a list of those (multi_select), or a raw value for text/number/boolean/list/map questions.
    For single_select questions with a config_path, an unmatched free-text answer is stored verbatim.
    """
    sets, followups = _resolve(q, answer)
    also = getattr(q, "also_sets", None) or {}
    return {**sets, **also}, followups


def _resolve(q: Question, answer: Any) -> tuple[dict[str, Any], list[str]]:
    followups: list[str] = []
    if q.options and q.type in ("single_select", "multi_select", "boolean"):
        picks = answer if isinstance(answer, list) and q.type == "multi_select" else [answer]
        sets: dict[str, Any] = {}
        chosen = []
        for a in picks:
            opt = _match_option(q, a)
            if opt is None:
                if q.type == "single_select" and q.config_path and isinstance(a, str) and not a.strip().isdigit():
                    return {q.config_path: a.strip()}, followups
                raise ValueError(f"'{a}' is not an option of {q.id}: {[o.label for o in q.options]}")
            chosen.append(opt)
            sets.update(opt.sets)
            if opt.followup:
                followups.append(opt.followup)
        if q.type == "multi_select" and q.config_path and not any(o.sets for o in chosen):
            sets[q.config_path] = [o.label for o in chosen]
        elif not sets and q.config_path:
            sets[q.config_path] = chosen[0].label
        return sets, followups
    tp = target_path(q)
    if not tp:
        return {}, followups
    return {tp: _coerce(q, answer)}, followups


def _match_option(q: Question, a: Any):
    if isinstance(a, int) or (isinstance(a, str) and a.strip().isdigit()):
        i = int(a)
        return q.options[i] if 0 <= i < len(q.options) else None
    s = str(a).strip().lower()
    for o in q.options:
        if o.label.lower() == s:
            return o
    hits = [o for o in q.options if o.label.lower().startswith(s)]
    return hits[0] if len(hits) == 1 else None


def _coerce(q: Question, a: Any) -> Any:
    if q.type == "number":
        return float(a) if not isinstance(a, (int, float)) else a
    if q.type == "boolean":
        return a if isinstance(a, bool) else str(a).lower() in ("y", "yes", "true", "1")
    if q.type == "list" and isinstance(a, str):
        if a.strip().lower() in ("none", "no", "-", ""):
            return []
        return [x.strip() for x in a.split(",") if x.strip()]
    if q.type in ("map", "list") and isinstance(a, str):
        import json
        try:
            return json.loads(a)
        except ValueError:
            pass
    return a
