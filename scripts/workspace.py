#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""系统化规则（systematic-rules）创作工作区管理工具 v3。

功能：首次用户语言锁定与中英文参考语言包 + 任意语言自定义语言包、按需求定制文件夹规划（--plan）、
工作区初始化、文件夹登记、状态快照、按时间与文件夹的改动记录、自动验证（结构审计 + 项目检查命令）、
Bug 清单（首次出现/修复时间）、文件定位、素材样张闸门、团队智能体与任务状态快照（team）、
交付前清理（询问确认 → 压缩/分卷 → 移入回收站）与审计。仅依赖 Python 标准库（Python 3.8+）。
"""

from __future__ import annotations

import argparse
import copy
import fnmatch
import json
import os
import re
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCHEMA_VERSION = 2
BUGS_SCHEMA_VERSION = 1

PROJECT_FILE = "project.json"
STATE_FILE = "state.json"
STATE_MD = "state.md"
RULES_FILE = "rules.md"
TOOLS_FILE = "tools.md"
CHANGELOG_FILE = "changelog.jsonl"
BUGS_FILE = "bugs.json"
GATE_FILE = "asset_gate.json"
TEAM_FILE = "team.json"
TEAM_SCHEMA_VERSION = 1
README_FILE = "README.md"
REQUIRED_MANAGEMENT_FILES = (
    PROJECT_FILE,
    STATE_FILE,
    STATE_MD,
    RULES_FILE,
    TOOLS_FILE,
    CHANGELOG_FILE,
    BUGS_FILE,
    TEAM_FILE,
    GATE_FILE,
)

AUTH_START = "<!-- AUTO:AUTH:START -->"
AUTH_END = "<!-- AUTO:AUTH:END -->"
DOMAINS_START = "<!-- AUTO:DOMAINS:START -->"
DOMAINS_END = "<!-- AUTO:DOMAINS:END -->"

FRESHNESS_TOLERANCE_SECONDS = 3.0
CHANGE_DISPLAY_LIMIT = 20
PROGRESS_DISPLAY_LIMIT = 10
FILE_INDEX_LIMIT = 200
CHECK_OUTPUT_EXCERPT = 800

SKILL_ROOT = Path(__file__).resolve().parent.parent
LOCALES_DIR = SKILL_ROOT / "assets" / "locales"

GATE_LABEL_KEYS = (
    "sample_generated",
    "sample_failed",
    "sample_passed",
    "batch_authorized",
    "batch_completed",
    "abandoned",
)
GATE_SAMPLE_ALLOWED = ("sample_failed", "batch_completed", "abandoned")

LIST_FLAGS = [
    ("done", "completed"),
    ("doing", "in_progress"),
    ("pending", "pending"),
    ("blocked", "blocked"),
    ("next", "next_steps"),
    ("question", "open_questions"),
]
CLEAR_MAP = dict(LIST_FLAGS)

KIND_ALIASES = {
    "novel": "novel",
    "小说": "novel",
    "网文": "novel",
    "故事": "novel",
    "roman": "novel",
    "小説": "novel",
    "game": "game",
    "游戏": "game",
    "jeu": "game",
    "ゲーム": "game",
    "general": "general",
    "通用": "general",
    "通用创作": "general",
    "其他": "general",
    "other": "general",
    "création générale": "general",
    "creation generale": "general",
    "汎用制作": "general",
}

GENERATED_DIR_NAMES = {
    "build", "dist", "构建", "ビルド", "compilation",
}
CACHE_DIR_NAMES = {"__pycache__", "node_modules", "venv"}

SCAN_SKIP_DIRS = {
    "__pycache__", "node_modules", "venv", "build", "dist",
    "draft", "drafts", "sample", "samples", "process",
    "草稿", "过程", "构建", "样张",
    "プロット", "制作過程", "サンプル", "ビルド",
    "brouillons", "brouillon", "processus", "echantillons", "echantillon", "compilation",
}

TEXT_EXTENSIONS = {
    ".md", ".markdown", ".txt", ".rst", ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx",
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".html", ".htm", ".css", ".scss",
    ".sass", ".less", ".vue", ".svelte", ".c", ".h", ".cpp", ".cc", ".hpp", ".cs", ".java",
    ".kt", ".kts", ".gd", ".lua", ".rb", ".go", ".rs", ".php", ".sql", ".sh", ".bash", ".bat",
    ".cmd", ".ps1", ".xml", ".csv", ".tsv", ".gml", ".swift", ".m", ".mm", ".dart", ".qml",
    ".glsl", ".frag", ".vert", ".wgsl", ".hlsl", ".shader", ".tres",
}

PLACEHOLDER_RE = re.compile(
    r"(?i)(?:\bTODO\b|\bFIXME\b|\bTBD\b|\bTBA\b|Lorem ipsum|coming soon|not implemented|"
    r"NotImplementedError|占位符|占位文本|占位文件|待补充|待补全|待补|待实现|待完成|待制作|此处省略)"
)


class WorkspaceError(Exception):
    """可直接展示给调用方的业务错误。"""


# ---------------------------------------------------------------------------
# 通用小工具
# ---------------------------------------------------------------------------


def iso_now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def parse_iso(value: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("空时间")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return dt


def normalize_time_arg(raw: str) -> str:
    """接受 ISO 日期/时间或“2026年12月10日 14:30”形式，返回带时区的 ISO。"""
    text = one_line(raw)
    if not text:
        raise WorkspaceError("时间不能为空")
    match = re.fullmatch(
        r"(\d{4})年(\d{1,2})月(\d{1,2})日(?:\s*(\d{1,2})[:：](\d{2}))?", text
    )
    try:
        if match:
            year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
            hour = int(match.group(4) or 0)
            minute = int(match.group(5) or 0)
            dt = datetime(year, month, day, hour, minute).astimezone()
            return dt.isoformat(timespec="seconds")
        if re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", text):
            dt = datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=datetime.now().astimezone().tzinfo)
            return dt.isoformat(timespec="seconds")
        return parse_iso(text).isoformat(timespec="seconds")
    except WorkspaceError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise WorkspaceError(f"无法识别时间「{raw}」；请用 YYYY-MM-DD 或 YYYY-MM-DD HH:MM 或 ISO 8601") from exc


def one_line(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split())


def md_cell(value: Any) -> str:
    return one_line(value).replace("|", "\\|")


def clean_list(values: Optional[List[str]]) -> List[str]:
    result: List[str] = []
    for raw in values or []:
        item = one_line(raw)
        if item and item not in result:
            result.append(item)
    return result


def read_text(path: Path) -> str:
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return f.read().replace("\r\n", "\n").replace("\r", "\n")


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    os.replace(tmp, path)


def read_json(path: Path) -> Any:
    if not path.is_file():
        raise WorkspaceError(f"文件不存在：{path}")
    try:
        return json.loads(read_text(path))
    except json.JSONDecodeError as exc:
        raise WorkspaceError(f"JSON 解析失败：{path}（{exc}）") from exc


def write_json(path: Path, data: Any) -> None:
    write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def resolve_root(raw: str) -> Path:
    return Path(raw).expanduser().resolve()


def normalize_kind(raw: str, allow_custom: bool = False) -> str:
    key = str(raw).strip().lower()
    if key in KIND_ALIASES:
        return KIND_ALIASES[key]
    if allow_custom:
        value = one_line(raw)
        if value:
            return value
        raise WorkspaceError("--kind 不能为空")
    raise WorkspaceError(
        f"未知的作品类型「{raw}」；使用 --plan 自定义文件夹方案时可用任意 --kind 名称；"
        "不传 --plan 时仅支持：novel（小说）、game（游戏）、general（通用创作）"
    )


# ---------------------------------------------------------------------------
# 多语言语言包
# ---------------------------------------------------------------------------


_LOCALE_CACHE: Optional[Dict[str, Dict[str, Any]]] = None


def load_locale_file(path: Path) -> Dict[str, Any]:
    try:
        data = json.loads(read_text(path))
    except FileNotFoundError as exc:
        raise WorkspaceError(f"语言包不存在：{path}") from exc
    except Exception as exc:  # noqa: BLE001
        raise WorkspaceError(f"语言包 JSON 解析失败：{path}（{exc}）") from exc
    if not isinstance(data, dict):
        raise WorkspaceError(f"语言包格式错误（顶层应为对象）：{path}")
    return data


def builtin_locales() -> Dict[str, Dict[str, Any]]:
    global _LOCALE_CACHE
    if _LOCALE_CACHE is not None:
        return _LOCALE_CACHE
    if not LOCALES_DIR.is_dir():
        raise WorkspaceError(f"缺少语言包目录：{LOCALES_DIR}")
    packs: Dict[str, Dict[str, Any]] = {}
    for path in sorted(LOCALES_DIR.glob("*.json")):
        data = load_locale_file(path)
        code = str(data.get("code") or path.stem).strip().lower()
        data["code"] = code
        packs[code] = data
    if "en" not in packs or "zh" not in packs:
        raise WorkspaceError(f"语言包目录缺少基础语言包（zh/en）：{LOCALES_DIR}")
    _LOCALE_CACHE = packs
    return packs


def locale_aliases() -> Dict[str, str]:
    aliases: Dict[str, str] = {}
    for code, pack in builtin_locales().items():
        aliases[code.lower()] = code
        for alias in pack.get("aliases") or []:
            aliases[str(alias).strip().lower()] = code
    return aliases


def deep_merge(base: Any, override: Any) -> Any:
    if isinstance(base, dict) and isinstance(override, dict):
        result = copy.deepcopy(base)
        for key, value in override.items():
            if key in result:
                result[key] = deep_merge(result[key], value)
            else:
                result[key] = copy.deepcopy(value)
        return result
    return copy.deepcopy(override)


def _check_ui_shape(ui: Any, template: Any, prefix: str = "ui") -> None:
    if isinstance(template, dict):
        if not isinstance(ui, dict):
            raise WorkspaceError(f"语言包字段 {prefix} 应为对象")
        for key, value in template.items():
            if key not in ui:
                raise WorkspaceError(f"语言包缺少字段：{prefix}.{key}")
            _check_ui_shape(ui[key], value, f"{prefix}.{key}")
    elif isinstance(template, str):
        if not isinstance(ui, str) or not ui.strip():
            raise WorkspaceError(f"语言包字段 {prefix} 应为非空字符串")
    elif isinstance(template, list):
        if not isinstance(ui, list):
            raise WorkspaceError(f"语言包字段 {prefix} 应为数组")


def validate_folder_name(name: str, label: str) -> str:
    text = str(name).strip()
    if (
        not text
        or text in (".", "..")
        or text.startswith(".")
        or "/" in text
        or "\\" in text
        or text != text.rstrip("/\\")
    ):
        raise WorkspaceError(f"{label}「{name}」非法：必须是单层文件夹名，不能包含路径分隔符或以点开头")
    return text


def _validate_blueprint(blueprint: Any, system_dir: str, where: str) -> str:
    if not isinstance(blueprint, dict):
        raise WorkspaceError(f"{where} 格式错误")
    label = blueprint.get("label")
    domains = blueprint.get("domains")
    optional = blueprint.get("optional")
    rules = blueprint.get("rules")
    pending = blueprint.get("pending")
    if not isinstance(label, str) or not label.strip():
        raise WorkspaceError(f"{where}.label 不能为空")
    if not isinstance(domains, list) or not domains:
        raise WorkspaceError(f"{where}.domains 不能为空")
    if not isinstance(optional, list) or not isinstance(rules, list) or not isinstance(pending, list):
        raise WorkspaceError(f"{where} 的 optional/rules/pending 应为数组")
    seen: List[str] = []
    for item in domains:
        if not isinstance(item, dict):
            raise WorkspaceError(f"{where}.domains 条目格式错误")
        path = validate_folder_name(str(item.get("path", "")), "文件夹名")
        if path == system_dir:
            raise WorkspaceError(f"文件夹「{path}」不能与系统管理文件夹同名")
        if path in seen:
            raise WorkspaceError(f"{where} 文件夹重复：{path}")
        seen.append(path)
        for field in ("label", "purpose", "not_for"):
            if not isinstance(item.get(field), str) or not item.get(field, "").strip():
                raise WorkspaceError(f"{where} 文件夹「{path}」缺少 {field}")
    for item in optional:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str) or not str(item.get("path")).strip():
            raise WorkspaceError(f"{where}.optional 条目格式错误")
        if not isinstance(item.get("purpose"), str) or not item.get("purpose", "").strip():
            raise WorkspaceError(f"{where}.optional「{item.get('path')}」缺少 purpose")
        path = validate_folder_name(str(item["path"]), "可选文件夹名")
        if path == system_dir or path in seen:
            raise WorkspaceError(f"可选文件夹「{path}」与已有文件夹重名")
        seen.append(path)
    for rule in rules:
        if not isinstance(rule, str) or not rule.strip():
            raise WorkspaceError(f"{where}.rules 条目应为非空字符串")
    for item in pending:
        if not isinstance(item, str) or not item.strip():
            raise WorkspaceError(f"{where}.pending 条目应为非空字符串")
    return label.strip()


def validate_pack(pack: Dict[str, Any], require_kind: Optional[str]) -> None:
    for key in ("system_dir", "asset_root", "sample_dirname"):
        if not isinstance(pack.get(key), str) or not pack.get(key).strip():
            raise WorkspaceError(f"语言包缺少 {key}")
    validate_folder_name(pack["system_dir"], "系统管理文件夹名")
    validate_folder_name(pack["asset_root"], "素材根文件夹名")
    validate_folder_name(pack["sample_dirname"], "样张文件夹名")
    if not isinstance(pack.get("months"), list) or len(pack["months"]) != 12:
        raise WorkspaceError("语言包 months 必须为 12 个月份名称数组")
    if not isinstance(pack.get("date_pattern"), str) or not pack.get("date_pattern"):
        raise WorkspaceError("语言包缺少 date_pattern")
    kinds = pack.get("kinds")
    if kinds is None:
        kinds = {}
    if not isinstance(kinds, dict):
        raise WorkspaceError("语言包 kinds 应为对象")
    if require_kind is not None and require_kind not in kinds:
        raise WorkspaceError(f"语言包缺少 {require_kind} 类型的文件夹蓝本（kinds.{require_kind}）")
    for kind, blueprint in kinds.items():
        _validate_blueprint(blueprint, pack["system_dir"], f"语言包 kinds.{kind}")
    template_ui = builtin_locales()["en"]["ui"]
    _check_ui_shape(pack.get("ui"), template_ui)


def load_plan(path_raw: str) -> Dict[str, Any]:
    """读取项目定制文件夹规划 JSON（不受内置模板限制）。"""
    path = Path(path_raw).expanduser().resolve()
    if not path.is_file():
        raise WorkspaceError(f"文件夹规划文件不存在：{path_raw}")
    try:
        raw = json.loads(read_text(path))
    except Exception as exc:  # noqa: BLE001
        raise WorkspaceError(f"文件夹规划 JSON 解析失败：{path_raw}（{exc}）") from exc
    if not isinstance(raw, dict):
        raise WorkspaceError("文件夹规划顶层应为对象：label/domains/optional/rules/pending")
    raw.setdefault("optional", [])
    raw.setdefault("rules", [])
    raw.setdefault("pending", [])
    if not isinstance(raw.get("label"), str) or not raw.get("label", "").strip():
        raise WorkspaceError("文件夹规划缺少 label（项目类型/方案名称，如 建模、作文、数学计算、教育视频、RPG 游戏）")
    return {
        "label": raw["label"].strip(),
        "domains": raw.get("domains"),
        "optional": raw.get("optional") if isinstance(raw.get("optional"), list) else raw.get("optional"),
        "rules": raw.get("rules"),
        "pending": raw.get("pending"),
    }


def resolve_pack(
    lang_raw: Optional[str],
    pack_path: Optional[str],
    kind: str,
    need_kind: bool = True,
) -> Dict[str, Any]:
    """根据 --lang / --lang-pack 解析语言包。内置仅中文/英文参考模板；其他语言用自定义语言包。"""
    if not lang_raw or not str(lang_raw).strip():
        raise WorkspaceError(
            "必须显式传 --lang：新项目传用户首次发言的语言（zh/en，或其他语言代码配合 --lang-pack）；"
            "--adopt 接管/继续已有工作文件夹时传当前工作文件夹已有语言"
        )
    builtin = builtin_locales()
    if pack_path:
        custom_path = Path(pack_path).expanduser().resolve()
        raw = load_locale_file(custom_path)
        en = builtin["en"]
        raw_kinds = raw.get("kinds") if isinstance(raw.get("kinds"), dict) else {}
        if need_kind and kind not in raw_kinds:
            raise WorkspaceError(
                f"自定义语言包 {custom_path} 缺少 {kind} 类型的文件夹蓝本（kinds.{kind}）；"
                "请参考 assets/locales/en.json 或 zh.json 补齐，或使用 --plan 提供定制文件夹规划"
            )
        pack = {
            "code": str(raw.get("code") or (lang_raw.strip().lower() if lang_raw else "custom")),
            "label": str(raw.get("label") or raw.get("code") or lang_raw or "Custom"),
            "aliases": raw.get("aliases") or [],
            "system_dir": raw.get("system_dir") or "",
            "asset_root": raw.get("asset_root") or "",
            "sample_dirname": raw.get("sample_dirname") or "",
            "months": raw.get("months") or en["months"],
            "date_pattern": raw.get("date_pattern") or en["date_pattern"],
            "kinds": {kind: copy.deepcopy(raw_kinds[kind])} if need_kind else {},
            "ui": deep_merge(en["ui"], raw.get("ui") or {}),
        }
        validate_pack(pack, kind if need_kind else None)
        return pack

    key = str(lang_raw).strip().lower()
    code = locale_aliases().get(key)
    if not code:
        raise WorkspaceError(
            f"语言「{lang_raw}」没有内置模板（内置仅提供中文 zh 与 English en 两个参考模板）。"
            f"请参考 assets/locales/zh.json 或 en.json 生成该语言的语言包 JSON，"
            f"再用 --lang {key or 'code'} --lang-pack <语言包.json> 初始化（结构见 references/language-packs.md）。"
        )
    pack = copy.deepcopy(builtin[code])
    validate_pack(pack, kind if need_kind else None)
    return pack


def project_ui(project: Dict[str, Any]) -> Dict[str, Any]:
    ui = project.get("ui")
    if not isinstance(ui, dict):
        raise WorkspaceError("project.json 缺少 ui 语言配置，工作区可能已损坏")
    return ui


def tr(project: Dict[str, Any], key: str, **kwargs: Any) -> str:
    """读取 project['ui'] 内以点分隔的模板并格式化。"""
    cur: Any = project_ui(project)
    for part in key.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise WorkspaceError(f"语言配置缺少字段：ui.{key}")
        cur = cur[part]
    text = str(cur)
    if kwargs:
        return text.format(**kwargs)
    return text


def fill_placeholders(text: Any, project: Dict[str, Any]) -> str:
    return (
        str(text)
        .replace("{sys}", project.get("system_dir", ""))
        .replace("{sample}", project.get("sample_dir", ""))
        .replace("{lang_label}", project.get("lang_label", ""))
    )


def fmt_dt(value: Any, project: Dict[str, Any], with_time: bool = True) -> str:
    if value is None or value == "":
        return "-"
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = parse_iso(str(value))
        except Exception:  # noqa: BLE001
            return str(value)
    ui = project.get("ui") or {}
    months = ui.get("months") or ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    pattern = ui.get("date_pattern") or "{y}-{m}-{d}"
    mon = months[(dt.month - 1) % 12] if isinstance(months, list) and len(months) == 12 else str(dt.month)
    text = str(pattern).format(y=dt.year, m=dt.month, d=dt.day, mon=mon)
    if with_time:
        text += f" {dt.hour:02d}:{dt.minute:02d}"
    return text


def fmt_mtime(mtime: float, project: Dict[str, Any]) -> str:
    return fmt_dt(datetime.fromtimestamp(mtime).astimezone(), project, with_time=True)


# ---------------------------------------------------------------------------
# 路径与加载
# ---------------------------------------------------------------------------


def discover_system_dir(root: Path) -> Optional[str]:
    if not root.is_dir():
        return None
    try:
        children = sorted(root.iterdir(), key=lambda p: p.name)
    except OSError:
        return None
    for child in children:
        if not child.is_dir() or child.name.startswith("."):
            continue
        pj = child / PROJECT_FILE
        if not pj.is_file():
            continue
        try:
            data = json.loads(read_text(pj))
        except Exception:  # noqa: BLE001
            continue
        if (
            isinstance(data, dict)
            and data.get("schema_version") == SCHEMA_VERSION
            and data.get("system_dir") == child.name
        ):
            return child.name
    return None


def sys_root(root: Path, project: Dict[str, Any]) -> Path:
    return root / project["system_dir"]


def default_gate() -> Dict[str, Any]:
    return {"schema_version": 1, "active_family": None, "families": {}, "updated_at": None}


def default_bugs() -> Dict[str, Any]:
    return {"schema_version": BUGS_SCHEMA_VERSION, "next_id": 1, "bugs": []}


def default_team() -> Dict[str, Any]:
    return {
        "schema_version": TEAM_SCHEMA_VERSION,
        "updated_at": None,
        "requirements_complete": None,
        "budget_confirmed": None,
        "budget_note": "",
        "note": "",
        "next_agent_seq": 1,
        "next_task_seq": 1,
        "agents": [],
        "tasks": [],
        "bug_routes": [],
    }


def load_team(root: Path, project: Dict[str, Any]) -> Dict[str, Any]:
    path = sys_root(root, project) / TEAM_FILE
    if not path.is_file():
        return default_team()
    data = read_json(path)
    if not isinstance(data, dict):
        raise WorkspaceError(f"{project['system_dir']}/{TEAM_FILE} 格式异常：顶层应为对象")
    for key in ("agents", "tasks", "bug_routes"):
        if not isinstance(data.get(key), list):
            raise WorkspaceError(f"{project['system_dir']}/{TEAM_FILE} 格式异常：缺少 {key} 数组")
    data.setdefault("schema_version", TEAM_SCHEMA_VERSION)
    data.setdefault("updated_at", None)
    data.setdefault("requirements_complete", None)
    data.setdefault("budget_confirmed", None)
    data.setdefault("budget_note", "")
    data.setdefault("note", "")
    data.setdefault("next_agent_seq", len(data["agents"]) + 1)
    data.setdefault("next_task_seq", len(data["tasks"]) + 1)
    return data


def load_project(root: Path) -> Dict[str, Any]:
    sysdir = discover_system_dir(root)
    if not sysdir:
        raise WorkspaceError(
            "未找到系统管理文件夹（project.json），请确认项目根目录，或先运行 init 初始化工作区"
        )
    project = read_json(root / sysdir / PROJECT_FILE)
    if not isinstance(project, dict):
        raise WorkspaceError(f"{sysdir}/{PROJECT_FILE} 格式异常：顶层应为对象")
    return project


def load_state(root: Path, project: Dict[str, Any]) -> Dict[str, Any]:
    path = sys_root(root, project) / STATE_FILE
    if not path.is_file():
        raise WorkspaceError(f"未找到 {project['system_dir']}/{STATE_FILE}，工作区可能未完整初始化")
    state = read_json(path)
    if not isinstance(state, dict):
        raise WorkspaceError(f"{project['system_dir']}/{STATE_FILE} 格式异常：顶层应为对象")
    return state


def load_gate(root: Path, project: Dict[str, Any]) -> Dict[str, Any]:
    path = sys_root(root, project) / GATE_FILE
    if not path.is_file():
        return default_gate()
    gate = read_json(path)
    if not isinstance(gate, dict):
        raise WorkspaceError(f"{project['system_dir']}/{GATE_FILE} 格式异常：顶层应为对象")
    gate.setdefault("schema_version", 1)
    gate.setdefault("active_family", None)
    gate.setdefault("families", {})
    gate.setdefault("updated_at", None)
    return gate


def load_bugs(root: Path, project: Dict[str, Any]) -> Dict[str, Any]:
    path = sys_root(root, project) / BUGS_FILE
    if not path.is_file():
        return default_bugs()
    data = read_json(path)
    if not isinstance(data, dict) or not isinstance(data.get("bugs"), list):
        raise WorkspaceError(f"{project['system_dir']}/{BUGS_FILE} 格式异常：缺少 bugs 数组")
    data.setdefault("schema_version", BUGS_SCHEMA_VERSION)
    data.setdefault("next_id", len(data["bugs"]) + 1)
    return data


def load_workspace(
    root_arg: str,
) -> Tuple[Path, Dict[str, Any], Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    root = resolve_root(root_arg)
    project = load_project(root)
    state = load_state(root, project)
    gate = load_gate(root, project)
    bugs = load_bugs(root, project)
    return root, project, state, gate, bugs


def append_changelog(root: Path, project: Dict[str, Any], record: Dict[str, Any]) -> None:
    path = sys_root(root, project) / CHANGELOG_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def normalize_rel(
    root: Path,
    project: Dict[str, Any],
    raw: str,
    *,
    must_exist: bool = False,
    label: str = "路径",
) -> Tuple[str, Path]:
    """规范为项目根内 POSIX 相对路径；禁止进入系统管理文件夹。"""
    text = str(raw).strip()
    if not text:
        raise WorkspaceError(f"{label}不能为空")
    text = text.replace("\\", "/")
    candidate = Path(text)
    if candidate.is_absolute() or candidate.drive:
        try:
            rel = candidate.resolve().relative_to(root)
        except ValueError as exc:
            raise WorkspaceError(f"{label}必须位于项目根目录内：{raw}") from exc
    else:
        rel = Path(os.path.normpath(text))
    parts = [part for part in rel.parts if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        raise WorkspaceError(f"{label}必须是项目根目录内的相对路径：{raw}")
    sysdir = project.get("system_dir", "_system")
    if parts[0] == sysdir:
        raise WorkspaceError(f"{label}不能位于系统管理文件夹（{sysdir}/）内：{raw}")
    posix = "/".join(parts)
    target = root.joinpath(*parts)
    if must_exist and not target.exists():
        raise WorkspaceError(f"{label}不存在：{posix}")
    return posix, target


def domain_paths(project: Dict[str, Any]) -> List[str]:
    return [str(item.get("path")) for item in project.get("domains") or [] if isinstance(item, dict)]


def validate_project_folder(project: Dict[str, Any], raw: str, label: str) -> str:
    name = str(raw).strip().rstrip("/\\")
    if name == project.get("system_dir") or name in domain_paths(project):
        return name
    registered = "、".join(domain_paths(project))
    raise WorkspaceError(f"{label}「{raw}」未登记；已登记文件夹：{registered or '（无）'}；新增请先用 domain add")


def _resolve_existing_file(root: Path, project: Dict[str, Any], raw: str, label: str) -> str:
    posix, target = normalize_rel(root, project, raw, must_exist=True, label=label)
    if not target.is_file():
        raise WorkspaceError(f"{label}必须是已存在的文件：{posix}")
    return posix


def _is_root_allowed_name(project: Dict[str, Any], name: str) -> bool:
    if "/" in name or "\\" in name:
        return False
    allowed_root = project.get("root_files_allowed") or {}
    return any(name == pattern or fnmatch.fnmatchcase(name, pattern) for pattern in allowed_root)


def _iter_allowed_root_files(root: Path, project: Dict[str, Any]) -> List[Path]:
    """已登记的根目录文件（不含 README.md），用于单文件大文件任务的新鲜度检查。"""
    try:
        entries = list(root.iterdir())
    except OSError:
        return []
    result: List[Path] = []
    for entry in entries:
        if entry.is_file() and entry.name != README_FILE and _is_root_allowed_name(project, entry.name):
            result.append(entry)
    return result


def collect_locations(
    root: Path,
    project: Dict[str, Any],
    files_raw: Optional[List[str]],
    folders_raw: Optional[List[str]],
) -> Tuple[List[str], List[str]]:
    files: List[str] = []
    folders: List[str] = []
    for raw in files_raw or []:
        posix = _resolve_existing_file(root, project, raw, "改动文件")
        if posix not in files:
            files.append(posix)
    for raw in folders_raw or []:
        name = validate_project_folder(project, raw, "所在文件夹")
        if name not in folders:
            folders.append(name)
    for item in files:
        if _is_root_allowed_name(project, item):
            continue
        top = item.split("/")[0]
        if top not in domain_paths(project):
            raise WorkspaceError(f"文件不在已登记的文件夹内：{item}；请先用 domain add 登记该顶层文件夹，或用 allow-root 登记该根目录文件")
        if top not in folders:
            folders.append(top)
    return files, folders


def parse_artifact_specs(
    root: Path, project: Dict[str, Any], raw_list: Optional[List[str]]
) -> List[Tuple[str, str]]:
    entries: List[Tuple[str, str]] = []
    default_status = tr(project, "artifact_default_status")
    for raw in raw_list or []:
        value = str(raw).strip()
        status = default_status
        if "#" in value:
            value, raw_status = value.rsplit("#", 1)
            status = one_line(raw_status)
            if not status:
                raise WorkspaceError("--artifact 的 #状态 不能为空")
        posix, _target = normalize_rel(root, project, value, must_exist=True, label="产物路径")
        entries.append((posix, status))
    return entries


def apply_artifacts(state: Dict[str, Any], entries: List[Tuple[str, str]], now: str) -> None:
    artifacts = state.setdefault("artifacts", [])
    for posix, status in entries:
        artifacts = [item for item in artifacts if item.get("path") != posix]
        artifacts.append({"path": posix, "status": status, "updated_at": now})
    state["artifacts"] = artifacts


def folder_inline(folders: List[str]) -> str:
    if not folders:
        return "-"
    return ", ".join(f"`{md_cell(item)}`" for item in folders)


def file_inline(files: List[str]) -> str:
    if not files:
        return "-"
    return ", ".join(f"`{md_cell(item)}`" for item in files)


# ---------------------------------------------------------------------------
# 内容文件扫描
# ---------------------------------------------------------------------------


def _skip_walk_dir(name: str) -> bool:
    lower = name.lower()
    return name.startswith(".") or lower in CACHE_DIR_NAMES or name in CACHE_DIR_NAMES


def _is_generated_dir(name: str) -> bool:
    return name in GENERATED_DIR_NAMES or name.lower() in GENERATED_DIR_NAMES


def collect_content_files(root: Path, project: Dict[str, Any]) -> List[Dict[str, Any]]:
    """列出各内容文件夹中的作品文件（跳过隐藏、缓存与生成产物文件夹）。"""
    result: List[Dict[str, Any]] = []
    for domain in project.get("domains") or []:
        folder = str(domain.get("path", ""))
        if not folder or _is_generated_dir(folder):
            continue
        base = root / folder
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(dn for dn in dirnames if not _skip_walk_dir(dn) and not _is_generated_dir(dn))
            for filename in sorted(filenames):
                if filename.startswith("."):
                    continue
                path = Path(dirpath) / filename
                try:
                    mtime = path.stat().st_mtime
                except OSError:
                    continue
                result.append(
                    {
                        "path": path.relative_to(root).as_posix(),
                        "folder": folder,
                        "mtime": mtime,
                    }
                )
    return result


def latest_content_change(root: Path, project: Dict[str, Any]) -> Tuple[float, Optional[str]]:
    latest: Tuple[float, Optional[str]] = (0.0, None)
    for item in collect_content_files(root, project):
        if item["mtime"] > latest[0]:
            latest = (item["mtime"], item["path"])
    for entry in _iter_allowed_root_files(root, project):
        try:
            mtime = entry.stat().st_mtime
        except OSError:
            continue
        if mtime > latest[0]:
            latest = (mtime, entry.name)
    return latest


def latest_watch_change(root: Path, project: Dict[str, Any]) -> Tuple[float, Optional[str]]:
    """作品文件 + 关键管理文件（不含 state.* 与 tools.md）的最新修改时间。"""
    latest: Tuple[float, Optional[str]] = (0.0, None)
    for domain in project.get("domains") or []:
        base = root / str(domain.get("path", ""))
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(
                dn for dn in dirnames if not _skip_walk_dir(dn) and not _is_generated_dir(dn)
            )
            for filename in sorted(filenames):
                if filename.startswith("."):
                    continue
                path = Path(dirpath) / filename
                try:
                    mtime = path.stat().st_mtime
                except OSError:
                    continue
                if mtime > latest[0]:
                    latest = (mtime, path.relative_to(root).as_posix())
    for entry in _iter_allowed_root_files(root, project):
        try:
            mtime = entry.stat().st_mtime
        except OSError:
            continue
        if mtime > latest[0]:
            latest = (mtime, entry.name)
    sysdir = project.get("system_dir", "")
    for extra in (PROJECT_FILE, RULES_FILE, GATE_FILE, BUGS_FILE, TEAM_FILE):
        path = root / sysdir / extra
        if path.is_file():
            try:
                mtime = path.stat().st_mtime
            except OSError:
                continue
            if mtime > latest[0]:
                latest = (mtime, f"{sysdir}/{extra}")
    return latest


def _should_skip_scan_dir(name: str) -> bool:
    lower = name.lower()
    return (
        name.startswith(".")
        or name in SCAN_SKIP_DIRS
        or lower in SCAN_SKIP_DIRS
        or "样张" in name
        or "サンプル" in name
        or "echantillon" in lower
    )


def scan_placeholders(root: Path, project: Dict[str, Any]) -> List[Dict[str, Any]]:
    hits: List[Dict[str, Any]] = []
    sample_dir = str(project.get("sample_dir") or "").replace("\\", "/").strip("/")
    for domain in project.get("domains") or []:
        folder = str(domain.get("path", ""))
        if _is_generated_dir(folder) or _should_skip_scan_dir(folder):
            continue
        base = root / folder
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(dn for dn in dirnames if not _should_skip_scan_dir(dn))
            for filename in sorted(filenames):
                if filename.startswith("."):
                    continue
                path = Path(dirpath) / filename
                if sample_dir:
                    rel_candidate = path.relative_to(root).as_posix()
                    if rel_candidate == sample_dir or rel_candidate.startswith(sample_dir + "/"):
                        continue
                if path.suffix.lower() not in TEXT_EXTENSIONS:
                    continue
                try:
                    if path.stat().st_size > 1_000_000:
                        continue
                    raw = path.read_bytes()
                except OSError:
                    continue
                if b"\x00" in raw[:4096]:
                    continue
                try:
                    text = raw.decode("utf-8-sig")
                except UnicodeDecodeError:
                    text = raw.decode("gb18030", errors="replace")
                rel = path.relative_to(root).as_posix()
                for lineno, line in enumerate(text.splitlines(), start=1):
                    for match in PLACEHOLDER_RE.finditer(line):
                        hits.append({"path": rel, "line": lineno, "token": match.group(0)})
                        if len(hits) >= 100:
                            return hits
    return hits


# ---------------------------------------------------------------------------
# Markdown 渲染
# ---------------------------------------------------------------------------


def domain_title(domain: Dict[str, Any]) -> str:
    path = one_line(domain.get("path", ""))
    label = one_line(domain.get("label", ""))
    if label and label != path:
        return f"`{path}`（{label}）"
    return f"`{path}`"


def render_auth_block(project: Dict[str, Any]) -> str:
    ui = project_ui(project)
    quality = ui["quality_auth"].get(project.get("quality_mode"), str(project.get("quality_mode", "")))
    autonomy = ui["autonomy_auth"].get(project.get("autonomy"), str(project.get("autonomy", "")))
    authorization = one_line(project.get("authorization", "")) or ui["default_authorization"]
    return "\n".join(
        [
            AUTH_START,
            f"- {ui['state_md']['meta_quality']}: {quality}",
            f"- {ui['state_md']['meta_autonomy']}: {autonomy}",
            f"- {ui['rules_md']['auth_basis']}: {authorization}",
            AUTH_END,
        ]
    )


def render_rules_domains_block(project: Dict[str, Any]) -> str:
    headers = project_ui(project)["rules_md"]["domains_headers"]
    lines = [
        DOMAINS_START,
        f"| {md_cell(headers[0])} | {md_cell(headers[1])} | {md_cell(headers[2])} |",
        "| --- | --- | --- |",
    ]
    for domain in project.get("domains") or []:
        lines.append(
            f"| {md_cell(domain_title(domain))} | {md_cell(fill_placeholders(domain.get('purpose', ''), project))} | {md_cell(fill_placeholders(domain.get('not_for', ''), project))} |"
        )
    lines.append(DOMAINS_END)
    return "\n".join(lines)


def render_readme_domains_block(project: Dict[str, Any]) -> str:
    headers = project_ui(project)["readme"]["domains_headers"]
    lines = [
        DOMAINS_START,
        f"| {md_cell(headers[0])} | {md_cell(headers[1])} |",
        "| --- | --- |",
    ]
    for domain in project.get("domains") or []:
        lines.append(
            f"| {md_cell(domain_title(domain))} | {md_cell(fill_placeholders(domain.get('purpose', ''), project))} |"
        )
    lines.append(DOMAINS_END)
    return "\n".join(lines)


def _replace_marker_block(text: str, start: str, end: str, block: str) -> Optional[str]:
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    if not pattern.search(text):
        return None
    return pattern.sub(lambda _match: block, text, count=1)


def _extract_marker_block(text: str, start: str, end: str) -> Optional[str]:
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    match = pattern.search(text)
    return match.group(0) if match else None


def sync_rules_file(root: Path, project: Dict[str, Any]) -> bool:
    path = sys_root(root, project) / RULES_FILE
    if not path.is_file():
        return False
    original = read_text(path)
    updated = _replace_marker_block(original, AUTH_START, AUTH_END, render_auth_block(project))
    if updated is None:
        return False
    updated = _replace_marker_block(updated, DOMAINS_START, DOMAINS_END, render_rules_domains_block(project))
    if updated is None:
        return False
    if updated != original:
        write_text(path, updated)
    return True


def sync_readme_domains(root: Path, project: Dict[str, Any]) -> None:
    path = root / README_FILE
    if not path.is_file():
        return
    original = read_text(path)
    updated = _replace_marker_block(original, DOMAINS_START, DOMAINS_END, render_readme_domains_block(project))
    if updated is not None and updated != original:
        write_text(path, updated)


def render_rules_md(project: Dict[str, Any], pack: Dict[str, Any]) -> str:
    kind = project["kind"]
    if isinstance(project.get("kind_rules"), list):
        rules = project.get("kind_rules") or []
    else:
        rules = ((pack.get("kinds") or {}).get(kind) or {}).get("rules") or []
    rm = project_ui(project)["rules_md"]
    lines: List[str] = [f"# {rm['title']}", ""]
    lines.extend(fill_placeholders(line, project) for line in rm["intro"])
    lines.extend(["", f"## {rm['s1_title']}", "", render_auth_block(project), ""])
    lines.extend(fill_placeholders(line, project) for line in rm["s1_body"])
    lines.extend(["", f"## {rm['s2_title']}", "", render_rules_domains_block(project), ""])
    lines.extend([f"### {rm['s2_optional_title']}", ""])
    optional = project.get("optional_domains") or []
    if optional:
        for item in optional:
            line = rm["optional_item"]
            line = line.replace("{path}", one_line(item.get("path", ""))).replace(
                "{purpose}", fill_placeholders(item.get("purpose", ""), project)
            )
            lines.append(line)
    else:
        lines.append(rm["optional_none"])
    lines.append("")
    lines.extend(fill_placeholders(line, project) for line in rm["s2_after_optional"])
    lines.extend(["", f"## {rm['s3_title']}", ""])
    for rule in rules:
        lines.append(f"- {fill_placeholders(rule, project)}")
    lines.extend(["", f"## {rm['s4_title']}", ""])
    lines.extend(fill_placeholders(line, project) for line in rm["s4_body"])
    lines.extend(["", f"## {rm['s5_title']}", ""])
    lines.extend(fill_placeholders(line, project) for line in rm["s5_body"])
    lines.extend(["", f"## {rm['s6_title']}", ""])
    lines.extend(fill_placeholders(line, project) for line in rm["s6_body"])
    return "\n".join(lines) + "\n"


def render_readme(project: Dict[str, Any]) -> str:
    r = project_ui(project)["readme"]
    sysdir = project["system_dir"]
    name = one_line(project.get("name", "")) or "Project"
    kind_label = one_line(project.get("kind_label", ""))
    lines = [
        f"# {name}",
        "",
        f"> **{r['type']}**: {kind_label}",
        f"> **{r['entry']}**: [{r['link_state']}]({sysdir}/{STATE_MD}) · [{r['link_rules']}]({sysdir}/{RULES_FILE}) · [{r['link_tools']}]({sysdir}/{TOOLS_FILE}) · [{r['link_project']}]({sysdir}/{PROJECT_FILE})",
        "",
        f"## {r['nav']}",
        "",
        render_readme_domains_block(project),
        "",
        f"## {r['rules_title']}",
        "",
    ]
    for rule in r["rules"]:
        lines.append(f"- {fill_placeholders(rule, project)}")
    lines.append("")
    return "\n".join(lines)


def render_tools_md(project: Dict[str, Any], state: Dict[str, Any]) -> str:
    tm = project_ui(project)["tools_md"]
    scan = state.get("tool_scan") or {}
    tools = scan.get("tools") or []
    scanned_at = scan.get("scanned_at")
    scanned_text = fmt_dt(scanned_at, project) if scanned_at else tm["not_scanned"]
    lines = [f"# {tm['title']}", "", f"> {tm['scanned_at']}: {scanned_text}"]
    for line in tm["intro"]:
        lines.append(f"> {fill_placeholders(line, project)}")
    lines.append("")
    headers = tm["headers"]
    lines.append("| " + " | ".join(md_cell(h) for h in headers) + " |")
    lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
    if tools:
        for tool in tools:
            cells = [
                md_cell(tool.get("name", "")),
                md_cell(tool.get("kind", "")),
                md_cell(tool.get("status", "")),
                md_cell(tool.get("purpose", "")),
                md_cell(tool.get("note", "")) or "-",
            ]
            lines.append("| " + " | ".join(cells) + " |")
    else:
        lines.append("| " + " | ".join(md_cell(x) for x in tm["empty"]) + " |")
    lines.append("")
    return "\n".join(lines)


def _md_bullets(items: Any, project: Dict[str, Any]) -> str:
    cleaned = [one_line(item) for item in (items or []) if one_line(item)]
    if not cleaned:
        return project_ui(project)["state_md"]["none"]
    return "\n".join(f"- {item}" for item in cleaned)


def _artifact_table(project: Dict[str, Any], artifacts: Any) -> str:
    sm = project_ui(project)["state_md"]
    items = artifacts or []
    if not items:
        return sm["artifacts_none"]
    lines = [
        f"| {sm['artifact_path']} | {sm['artifact_status']} | {sm['artifact_updated']} |",
        "| --- | --- | --- |",
    ]
    for item in items:
        lines.append(
            f"| `{md_cell(item.get('path', ''))}` | {md_cell(item.get('status', ''))} | {md_cell(fmt_dt(item.get('updated_at', ''), project))} |"
        )
    return "\n".join(lines)


def _gate_table(project: Dict[str, Any], gate: Dict[str, Any]) -> str:
    ui = project_ui(project)
    sm = ui["state_md"]
    families = (gate or {}).get("families") or {}
    if not families:
        return sm["gate_none"]
    lines = [
        f"| {sm['table_family']} | {sm['table_gate_status']} | {sm['table_sample']} | {sm['table_round']} | {sm['table_approval']} |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name, family in families.items():
        sample_path = family.get("sample_path")
        sample = f"`{md_cell(sample_path)}`" if sample_path else "-"
        approval = family.get("approval")
        if approval:
            via = ui["approval_user"] if approval.get("via") == "user" else ui["approval_self"]
        else:
            via = "-"
        status_key = family.get("status")
        status_label = ui["gate"].get(status_key, str(status_key))
        lines.append(
            f"| {md_cell(name)} | {md_cell(status_label)} | {sample} | {family.get('round', 0)} | {md_cell(via)} |"
        )
    return "\n".join(lines)


def _tools_summary(project: Dict[str, Any], state: Dict[str, Any]) -> str:
    sm = project_ui(project)["state_md"]
    scan = state.get("tool_scan") or {}
    tools = scan.get("tools") or []
    scanned_at = scan.get("scanned_at")
    if not scanned_at:
        return sm["tools_not_scanned"]
    lines = [
        f"- {sm['tools_scanned_at']}: {fmt_dt(scanned_at, project)}",
        f"- {sm['tools_count']}: {len(tools)}",
    ]
    for tool in tools:
        note = one_line(tool.get("note", ""))
        tail = f" ({note})" if note else ""
        lines.append(
            "- {name} | {kind} | {status}: {purpose}{tail}".format(
                name=one_line(tool.get("name", "")),
                kind=one_line(tool.get("kind", "")),
                status=one_line(tool.get("status", "")),
                purpose=one_line(tool.get("purpose", "")),
                tail=tail,
            )
        )
    return "\n".join(lines)


def _progress_section(project: Dict[str, Any], state: Dict[str, Any]) -> str:
    sm = project_ui(project)["state_md"]
    logs = list(state.get("progress_log") or [])[-PROGRESS_DISPLAY_LIMIT:]
    if not logs:
        return sm["none"]
    return "\n".join(
        f"- [{fmt_dt(item.get('at', ''), project)}] {sm['meta_revision']} {item.get('revision', '?')} · {one_line(item.get('phase', ''))}: {one_line(item.get('note', ''))}"
        for item in logs
    )


def _verification_label(project: Dict[str, Any], status: Optional[str]) -> str:
    ui = project_ui(project)
    if status == "passed":
        return ui["verify_passed"]
    if status == "failed":
        return ui["verify_failed"]
    return "-"


def _check_status_label(project: Dict[str, Any], status: Optional[str]) -> str:
    ui = project_ui(project)
    return (ui.get("check_status") or {}).get(status, str(status or "-"))


def _bug_where_inline(bug: Dict[str, Any]) -> str:
    parts: List[str] = []
    for folder in bug.get("folders") or []:
        parts.append(f"`{md_cell(folder)}`")
    for file in bug.get("files") or []:
        parts.append(f"`{md_cell(file)}`")
    return ", ".join(parts) if parts else "-"


def _render_changes_section(project: Dict[str, Any], state: Dict[str, Any]) -> List[str]:
    ui = project_ui(project)
    sm = ui["state_md"]
    lines = [f"## {sm['changes']}", ""]
    changes = list(state.get("changes") or [])
    if not changes:
        lines.extend([sm["changes_none"], ""])
        return lines
    shown = list(reversed(changes))[:CHANGE_DISPLAY_LIMIT]
    lines.extend([sm["changes_note"].format(n=len(shown)), ""])
    lines.append(
        f"| {sm['table_id']} | {sm['table_time']} | {sm['table_change']} | {sm['table_folders']} | {sm['table_files']} | {sm['table_verify']} | {sm['table_bugs']} |"
    )
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for change in shown:
        ver = change.get("verification") or {}
        vlabel = _verification_label(project, ver.get("status"))
        bug_parts: List[str] = []
        fixed_ids = set(change.get("bugs_fixed") or [])
        for bid in change.get("bugs_attempted") or []:
            mark = sm["bug_fixed_mark"] if bid in fixed_ids else sm["bug_failed_mark"]
            bug_parts.append(f"{bid} ({mark})")
        lines.append(
            "| {id} | {time} | {summary} | {folders} | {files} | {verify} | {bugs} |".format(
                id=md_cell(change.get("id", "")),
                time=md_cell(fmt_dt(change.get("at", ""), project)),
                summary=md_cell(change.get("summary", "")),
                folders=folder_inline(change.get("folders") or []),
                files=file_inline(change.get("files") or []),
                verify=md_cell(vlabel),
                bugs=md_cell(", ".join(bug_parts) if bug_parts else "-"),
            )
        )
    lines.append("")
    return lines


def _render_bugs_open_section(project: Dict[str, Any], bugs: Dict[str, Any]) -> List[str]:
    sm = project_ui(project)["state_md"]
    open_bugs = [b for b in bugs.get("bugs") or [] if b.get("status") == "open"]
    lines = [f"## {sm['bugs_open']}", ""]
    if not open_bugs:
        lines.extend([sm["bugs_open_none"], ""])
        return lines
    lines.extend([sm["bugs_open_note"].format(n=len(open_bugs)), ""])
    lines.append(
        f"| {sm['table_bug_id']} | {sm['table_bug_first_seen']} | {sm['table_bug_severity']} | {sm['table_bug_where']} | {sm['table_bug_title']} |"
    )
    lines.append("| --- | --- | --- | --- | --- |")
    for bug in open_bugs:
        title = one_line(bug.get("title", ""))
        detail = one_line(bug.get("detail", ""))
        text = f"{title} — {detail}" if detail else title
        lines.append(
            "| {id} | {first} | {sev} | {where} | {title} |".format(
                id=md_cell(bug.get("id", "")),
                first=md_cell(fmt_dt(bug.get("first_seen", ""), project)),
                sev=md_cell(bug.get("severity", "")) or "-",
                where=_bug_where_inline(bug),
                title=md_cell(text),
            )
        )
    lines.append("")
    return lines


def _render_bugs_fixed_section(project: Dict[str, Any], bugs: Dict[str, Any]) -> List[str]:
    ui = project_ui(project)
    sm = ui["state_md"]
    fixed = [b for b in bugs.get("bugs") or [] if b.get("status") == "fixed" and isinstance(b.get("fix"), dict)]

    def _key(bug: Dict[str, Any]) -> str:
        return str(bug.get("fix", {}).get("fixed_at", ""))

    fixed.sort(key=_key, reverse=True)
    lines = [f"## {sm['bugs_fixed']}", ""]
    if not fixed:
        lines.extend([sm["bugs_fixed_none"], ""])
        return lines
    lines.append(
        f"| {sm['table_bug_id']} | {sm['table_bug_first_seen']} | {sm['table_bug_fixed_at']} | {sm['table_bug_fix']} | {sm['table_bug_verify']} |"
    )
    lines.append("| --- | --- | --- | --- | --- |")
    for bug in fixed:
        fix = bug.get("fix") or {}
        title = one_line(bug.get("title", ""))
        fix_summary = one_line(fix.get("summary", ""))
        change_id = one_line(fix.get("change_id", ""))
        fix_text = f"{sm['fixed_prefix']}{title}"
        if fix_summary:
            fix_text += f" — {fix_summary}"
        if change_id:
            fix_text += f" ({change_id})"
        verified = fix.get("verify_status") or "passed"
        verify_label = _verification_label(project, "passed" if verified == "passed" else verified)
        lines.append(
            "| {id} | {first} | {fixed_at} | {fix_text} | {verify} |".format(
                id=md_cell(bug.get("id", "")),
                first=md_cell(fmt_dt(bug.get("first_seen", ""), project)),
                fixed_at=md_cell(fmt_dt(fix.get("fixed_at", ""), project)),
                fix_text=md_cell(fix_text),
                verify=md_cell(verify_label),
            )
        )
    lines.append("")
    return lines


def _render_verification_section(project: Dict[str, Any], state: Dict[str, Any]) -> List[str]:
    ui = project_ui(project)
    sm = ui["state_md"]
    lv = state.get("last_verification")
    lines = [f"## {sm['verification']}", ""]
    if not isinstance(lv, dict):
        lines.extend([sm["verification_none"], ""])
        return lines
    audit_block = lv.get("audit") or {}
    errors = audit_block.get("errors") or []
    warnings = audit_block.get("warnings") or []
    lines.extend(
        [
            f"- {sm['verification_at']}: {fmt_dt(lv.get('at', ''), project)}",
            f"- {sm['verification_result']}: {_verification_label(project, lv.get('status'))}",
            f"- {sm['verification_audit']}: {sm['audit_summary'].format(errors=len(errors), warnings=len(warnings))}",
        ]
    )
    checks = lv.get("checks") or []
    if not checks:
        lines.append(f"- {sm['verification_checks']}: {sm['checks_none']}")
    else:
        lines.append(f"- {sm['verification_checks']}:")
        for chk in checks:
            exit_code = chk.get("exit_code")
            exit_text = str(exit_code) if exit_code is not None else "-"
            lines.append(
                f"  - {one_line(chk.get('name', ''))}: {_check_status_label(project, chk.get('status'))} (exit {exit_text}) — `{md_cell(chk.get('command', ''))}`"
            )
    lines.append("")
    return lines


def _render_file_index_section(
    root: Path, project: Dict[str, Any], state: Dict[str, Any], bugs: Dict[str, Any]
) -> List[str]:
    sm = project_ui(project)["state_md"]
    lines = [f"## {sm['file_index']}", "", sm["file_index_note"], ""]
    content_files = collect_content_files(root, project)
    if not content_files:
        lines.extend([sm["file_index_none"], ""])
        return lines
    artifact_map = {
        str(item.get("path")): one_line(item.get("status", ""))
        for item in state.get("artifacts") or []
        if isinstance(item, dict)
    }
    open_bugs = [b for b in bugs.get("bugs") or [] if b.get("status") == "open"]
    bug_map: Dict[str, List[str]] = {}
    for bug in open_bugs:
        for path in bug.get("files") or []:
            bug_map.setdefault(str(path), []).append(str(bug.get("id", "")))
    by_folder: Dict[str, List[Dict[str, Any]]] = {}
    for item in content_files:
        by_folder.setdefault(item["folder"], []).append(item)
    shown = 0
    for domain in project.get("domains") or []:
        folder = str(domain.get("path", ""))
        items = by_folder.get(folder) or []
        if not items:
            continue
        heading = (
            sm["file_folder_meta"]
            .replace("{path}", folder)
            .replace("{count}", str(len(items)))
            .replace("{purpose}", fill_placeholders(domain.get("purpose", ""), project))
        )
        lines.extend([f"### {heading}", ""])
        lines.append(f"| {sm['table_file']} | {sm['table_mtime']} | {sm['table_artifact_status']} | {sm['table_open_bugs']} |")
        lines.append("| --- | --- | --- | --- |")
        for item in sorted(items, key=lambda x: x["path"]):
            if shown >= FILE_INDEX_LIMIT:
                break
            shown += 1
            rel = item["path"]
            lines.append(
                "| `{path}` | {mtime} | {status} | {bugs} |".format(
                    path=md_cell(rel),
                    mtime=md_cell(fmt_mtime(item["mtime"], project)),
                    status=md_cell(artifact_map.get(rel, "")) or "-",
                    bugs=md_cell(", ".join(bug_map.get(rel, []))) or "-",
                )
            )
        lines.append("")
    omitted = len(content_files) - shown
    if omitted > 0:
        lines.extend([sm["file_index_more"].format(n=omitted), ""])
    return lines


def _render_team_section(project: Dict[str, Any], team: Dict[str, Any]) -> List[str]:
    sm = project_ui(project)["state_md"]
    agents = [a for a in team.get("agents") or [] if isinstance(a, dict)]
    tasks = [t for t in team.get("tasks") or [] if isinstance(t, dict)]
    routes = [r for r in team.get("bug_routes") or [] if isinstance(r, dict)]
    lines: List[str] = [f"## {sm['team']}", ""]
    if (
        not agents
        and not tasks
        and not routes
        and team.get("requirements_complete") is None
        and team.get("budget_confirmed") is None
    ):
        lines.extend([sm["team_none"], ""])
        return lines

    def yes_no(value: Any) -> str:
        if value is True:
            return sm["team_yes"]
        if value is False:
            return sm["team_no"]
        return "-"

    lines.append(f"- {sm['team_requirements']}: {yes_no(team.get('requirements_complete'))}")
    lines.append(f"- {sm['team_budget']}: {yes_no(team.get('budget_confirmed'))}")
    budget_note = one_line(team.get("budget_note", "")) or one_line(team.get("note", ""))
    if budget_note:
        lines.append(f"- {sm['team_budget_note']}: {budget_note}")
    lines.append("")
    lines.extend([f"### {sm['team_agents']}", ""])
    if agents:
        lines.append(
            "| "
            + " | ".join(md_cell(x) for x in (sm["table_agent_id"], sm["table_agent_role"], sm["table_agent_scope"]))
            + " |"
        )
        lines.append("| --- | --- | --- |")
        for agent in agents:
            aid = one_line(agent.get("id", ""))
            name = one_line(agent.get("name", ""))
            who = f"{aid} — {name}" if name and name != aid else aid
            scopes = [one_line(s) for s in (agent.get("scopes") or []) if one_line(s)]
            lines.append(
                "| "
                + " | ".join(
                    [
                        md_cell(who),
                        md_cell(one_line(agent.get("role", ""))) or "-",
                        md_cell(", ".join(scopes)) or "-",
                    ]
                )
                + " |"
            )
    else:
        lines.append(sm["team_none"])
    lines.append("")
    lines.extend([f"### {sm['team_tasks']}", ""])
    status_map = sm.get("team_status") or {}
    if tasks:
        lines.append(
            "| "
            + " | ".join(
                md_cell(x)
                for x in (
                    sm["table_task_id"],
                    sm["table_task_title"],
                    sm["table_task_agent"],
                    sm["table_task_status"],
                    sm["table_task_snapshot"],
                )
            )
            + " |"
        )
        lines.append("| --- | --- | --- | --- | --- |")
        for task in tasks:
            snaps = [s for s in (task.get("snapshots") or []) if isinstance(s, dict)]
            latest = snaps[-1] if snaps else None
            if latest:
                snap_text = f"{fmt_dt(latest.get('at'), project)} {one_line(latest.get('summary', ''))}"
                if one_line(latest.get("next", "")):
                    snap_text += f" → {one_line(latest.get('next', ''))}"
                if one_line(latest.get("blocker", "")):
                    snap_text += f" ! {one_line(latest.get('blocker', ''))}"
            else:
                snap_text = "-"
            status_key = task.get("status")
            lines.append(
                "| "
                + " | ".join(
                    [
                        md_cell(one_line(task.get("id", ""))),
                        md_cell(one_line(task.get("title", ""))) or "-",
                        md_cell(one_line(task.get("agent_id", ""))) or "-",
                        md_cell(status_map.get(status_key, str(status_key or ""))),
                        md_cell(snap_text),
                    ]
                )
                + " |"
            )
    else:
        lines.append(sm["team_task_none"])
    lines.append("")
    lines.extend([f"### {sm['team_bug_routes']}", ""])
    latest_routes: Dict[str, Dict[str, Any]] = {}
    for route in routes:
        bug_id = one_line(route.get("bug_id", ""))
        if bug_id:
            latest_routes[bug_id] = route
    if latest_routes:
        for bug_id, route in latest_routes.items():
            text = f"- {bug_id} → {one_line(route.get('agent_id', ''))}"
            if one_line(route.get("task_id", "")):
                text += f" ({one_line(route.get('task_id', ''))})"
            if one_line(route.get("note", "")):
                text += f" — {one_line(route.get('note', ''))}"
            lines.append(text)
    else:
        lines.append(sm["team_bug_none"])
    lines.append("")
    return lines


def render_state_md(
    root: Path,
    project: Dict[str, Any],
    state: Dict[str, Any],
    gate: Dict[str, Any],
    bugs: Dict[str, Any],
    team: Optional[Dict[str, Any]] = None,
) -> str:
    if team is None:
        team = load_team(root, project)
    ui = project_ui(project)
    sm = ui["state_md"]
    name = one_line(project.get("name", "")) or "Project"
    kind_label = one_line(project.get("kind_label", "")) or one_line(project.get("kind", ""))
    phase = one_line(state.get("phase", "")) or "-"
    status_key = state.get("status")
    status_label = ui["status"].get(status_key, str(status_key or ""))
    quality = ui["quality_short"].get(project.get("quality_mode"), str(project.get("quality_mode", "")))
    autonomy = ui["autonomy_short"].get(project.get("autonomy"), str(project.get("autonomy", "")))
    summary = one_line(state.get("summary", "")) or sm["none"]
    objective = one_line(project.get("objective", "")) or sm["objective_missing"]
    lines: List[str] = [
        f"# {sm['title']}",
        "",
        f"> {sm['meta_project']}: {name} ({kind_label})",
        f"> {sm['meta_revision']}: {state.get('revision', 0)} · {sm['meta_updated']}: {fmt_dt(state.get('updated_at', ''), project)}",
        f"> {sm['meta_quality']}: {quality} · {sm['meta_autonomy']}: {autonomy}",
        f"> {sm['meta_phase']}: {phase} · {sm['meta_status']}: {status_label}",
        "",
        f"## {sm['current_summary']}",
        "",
        summary,
        "",
        f"## {sm['objective']}",
        "",
        objective,
        "",
    ]
    lines.extend(_render_changes_section(project, state))
    lines.extend(_render_bugs_open_section(project, bugs))
    lines.extend(_render_bugs_fixed_section(project, bugs))
    lines.extend(_render_verification_section(project, state))
    lines.extend(_render_file_index_section(root, project, state, bugs))
    for key, title_key in (
        ("completed", "completed"),
        ("in_progress", "in_progress"),
        ("pending", "pending"),
        ("blocked", "blocked"),
        ("next_steps", "next_steps"),
        ("decisions", "decisions"),
        ("open_questions", "open_questions"),
    ):
        lines.extend([f"## {sm[title_key]}", "", _md_bullets(state.get(key), project), ""])
    lines.extend([f"## {sm['artifacts']}", "", _artifact_table(project, state.get("artifacts")), ""])
    lines.extend([f"## {sm['gate']}", "", _gate_table(project, gate), ""])
    lines.extend(_render_team_section(project, team))
    lines.extend([f"## {sm['tools']}", "", _tools_summary(project, state), ""])
    logs_count = len(list(state.get("progress_log") or [])[-PROGRESS_DISPLAY_LIMIT:])
    lines.extend(
        [
            f"## {sm['recent_progress']}",
            "",
            sm["progress_limit_note"].format(n=logs_count),
            "",
            _progress_section(project, state),
            "",
        ]
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 状态刷新
# ---------------------------------------------------------------------------


def refresh(
    root: Path,
    project: Dict[str, Any],
    state: Dict[str, Any],
    gate: Dict[str, Any],
    bugs: Dict[str, Any],
    *,
    action: str,
    summary: str,
    note: str = "",
    files: Optional[List[str]] = None,
    meta: Optional[Dict[str, Any]] = None,
    progress_note: Optional[str] = None,
    project_dirty: bool = False,
    gate_dirty: bool = False,
    bugs_dirty: bool = False,
    team: Optional[Dict[str, Any]] = None,
    team_dirty: bool = False,
    now: Optional[str] = None,
) -> Tuple[int, str]:
    """更新快照（state.json + state.md）并追加只增不改的 changelog。"""
    now = now or iso_now()
    if project_dirty:
        project["updated_at"] = now
    state["revision"] = int(state.get("revision", 0)) + 1
    state["updated_at"] = now
    state.setdefault("progress_log", []).append(
        {
            "at": now,
            "revision": state["revision"],
            "phase": one_line(state.get("phase", "")),
            "note": one_line(progress_note or summary),
        }
    )
    sysdir = sys_root(root, project)
    if team is None:
        team = load_team(root, project)
    if project_dirty:
        write_json(sysdir / PROJECT_FILE, project)
    if gate_dirty:
        gate["updated_at"] = now
        write_json(sysdir / GATE_FILE, gate)
    if bugs_dirty:
        bugs["updated_at"] = now
        write_json(sysdir / BUGS_FILE, bugs)
    if team_dirty:
        team["updated_at"] = now
        write_json(sysdir / TEAM_FILE, team)
    write_json(sysdir / STATE_FILE, state)
    write_text(sysdir / STATE_MD, render_state_md(root, project, state, gate, bugs, team))
    append_changelog(
        root,
        project,
        {
            "at": now,
            "revision": state["revision"],
            "action": action,
            "phase": one_line(state.get("phase", "")),
            "summary": one_line(summary),
            "note": one_line(note),
            "files": files or [],
            "meta": meta or {},
        },
    )
    return state["revision"], now


# ---------------------------------------------------------------------------
# init
# ---------------------------------------------------------------------------


def cmd_init(args: argparse.Namespace) -> int:
    plan = load_plan(args.plan) if getattr(args, "plan", None) else None
    raw_kind = getattr(args, "kind", None)
    if raw_kind:
        kind = normalize_kind(raw_kind, allow_custom=plan is not None)
    elif plan is not None:
        kind = "custom"
    else:
        raise WorkspaceError(
            "--kind 不能为空：不使用 --plan 时仅支持 novel（小说）、game（游戏）、general（通用创作）；"
            "按创作需求定制文件夹请用 --plan <规划.json>（此时 --kind 可省略或用任意自定义名称）"
        )
    pack = resolve_pack(args.lang, args.lang_pack, kind, need_kind=plan is None)
    if plan is not None:
        _validate_blueprint(plan, pack["system_dir"], "--plan")
        blueprint = plan
    else:
        blueprint = pack["kinds"][kind]

    ui = copy.deepcopy(pack["ui"])
    ui["months"] = list(pack["months"])
    ui["date_pattern"] = pack["date_pattern"]

    name = one_line(args.name)
    if not name:
        raise WorkspaceError("项目名称不能为空")
    objective = one_line(args.objective)
    authorization = one_line(args.authorization)
    mode = args.mode
    autonomy = args.autonomy
    if (mode != "standard" or autonomy != "confirm") and not authorization:
        raise WorkspaceError(
            "使用随意模式或自主模式时，必须用 --authorization 记录用户原话或明确授权依据"
        )
    if not authorization:
        authorization = ui["default_authorization"]

    root = resolve_root(args.root)
    if root.exists() and not root.is_dir():
        raise WorkspaceError(f"项目根路径不是目录：{root}")
    root.mkdir(parents=True, exist_ok=True)

    if discover_system_dir(root):
        raise WorkspaceError(
            f"该目录已初始化系统化工作区：{root}。继续使用请读取快照并运行其他子命令，不要重复 init。"
        )
    sysdir_name = pack["system_dir"]
    sysdir = root / sysdir_name
    if sysdir.exists():
        if not sysdir.is_dir():
            raise WorkspaceError(f"系统管理文件夹「{sysdir_name}」已存在且不是文件夹，无法初始化：{sysdir}")
        leftovers = sorted(entry.name for entry in sysdir.iterdir())
        if leftovers:
            raise WorkspaceError(
                f"系统管理文件夹「{sysdir_name}」已存在且非空（{'、'.join(leftovers[:5])}），为避免覆盖已停止初始化；请先清理或换目录。"
            )

    entries = sorted(
        [entry for entry in root.iterdir() if not entry.name.startswith(".")],
        key=lambda item: item.name,
    )
    if entries and not args.adopt:
        sample = "、".join(entry.name for entry in entries[:6])
        raise WorkspaceError(
            f"目标目录非空（{sample}）。若要接管已有内容，请加 --adopt；否则请指定新的空目录。"
        )
    for domain in blueprint["domains"]:
        target = root / domain["path"]
        if target.exists() and not target.is_dir():
            raise WorkspaceError(f"文件夹 {domain['path']} 被同名文件占用，无法初始化：{target}")

    domains = [copy.deepcopy(domain) for domain in blueprint["domains"]]
    root_allow: Dict[str, str] = {README_FILE: "workspace entry README"}
    adopted_dirs: List[str] = []
    if args.adopt:
        existing_paths = {domain["path"] for domain in domains}
        for entry in entries:
            if entry.is_file():
                root_allow[entry.name] = ui["adopted_file_reason"]
            elif entry.is_dir():
                if entry.name in existing_paths or entry.name == sysdir_name:
                    continue
                domains.append(
                    {
                        "path": entry.name,
                        "label": entry.name,
                        "purpose": ui["adopt_dir_purpose"],
                        "not_for": ui["adopt_dir_not_for"],
                    }
                )
                adopted_dirs.append(entry.name)

    for domain in domains:
        (root / domain["path"]).mkdir(parents=True, exist_ok=True)
    if not sysdir.exists():
        sysdir.mkdir(parents=True, exist_ok=True)

    now = iso_now()
    project: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "name": name,
        "kind": kind,
        "kind_label": blueprint["label"],
        "kind_rules": [copy.deepcopy(rule) for rule in blueprint.get("rules") or []],
        "folder_plan": "custom" if plan is not None else "builtin",
        "lang": pack["code"],
        "lang_label": pack["label"],
        "lang_locked": True,
        "system_dir": sysdir_name,
        "sample_dir": f"{pack['asset_root']}/{pack['sample_dirname']}",
        "created_at": now,
        "updated_at": now,
        "objective": objective,
        "quality_mode": mode,
        "autonomy": autonomy,
        "authorization": authorization,
        "domains": domains,
        "optional_domains": [copy.deepcopy(item) for item in blueprint.get("optional") or []],
        "root_files_allowed": root_allow,
        "checks": [],
        "ui": ui,
    }
    for domain in project["domains"]:
        domain["purpose"] = fill_placeholders(domain.get("purpose", ""), project)
        domain["not_for"] = fill_placeholders(domain.get("not_for", ""), project)
    for item in project["optional_domains"]:
        item["purpose"] = fill_placeholders(item.get("purpose", ""), project)

    init_ui = ui["init"]
    pending = [fill_placeholders(init_ui["pending_tool_scan"], project)]
    open_questions: List[str] = []
    if objective:
        pending.append(init_ui["pending_objective_refine"])
    else:
        pending.append(init_ui["pending_objective_missing"])
        open_questions.append(init_ui["question_objective"])
    pending.extend(fill_placeholders(item, project) for item in blueprint.get("pending") or [])
    summary = fill_placeholders(
        init_ui["summary_objective"] if objective else init_ui["summary_no_objective"], project
    )
    next_steps = [
        fill_placeholders(init_ui["next_tool_scan"], project),
        fill_placeholders(init_ui["next_objective"], project),
        fill_placeholders(init_ui["next_unit"], project),
    ]
    state: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "revision": 1,
        "created_at": now,
        "updated_at": now,
        "phase": init_ui["phase"],
        "status": "in_progress",
        "summary": summary,
        "completed": [],
        "in_progress": [],
        "pending": clean_list(pending),
        "blocked": [],
        "next_steps": clean_list(next_steps),
        "decisions": [],
        "open_questions": clean_list(open_questions),
        "artifacts": [],
        "changes": [],
        "next_change_id": 1,
        "last_verification": None,
        "progress_log": [
            {
                "at": now,
                "revision": 1,
                "phase": init_ui["phase"],
                "note": tr(
                    project,
                    "progress.init",
                    kind=blueprint["label"],
                    quality=ui["quality_short"][mode],
                    autonomy=ui["autonomy_short"][autonomy],
                ),
            }
        ],
        "tool_scan": {"scanned_at": None, "tools": []},
    }
    gate = default_gate()
    bugs = default_bugs()
    team = default_team()

    readme_path = root / README_FILE
    readme_existed = readme_path.exists()
    if not readme_existed:
        write_text(readme_path, render_readme(project))
    write_text(sysdir / RULES_FILE, render_rules_md(project, pack))
    write_json(sysdir / PROJECT_FILE, project)
    write_json(sysdir / BUGS_FILE, bugs)
    write_json(sysdir / TEAM_FILE, team)
    write_json(sysdir / GATE_FILE, gate)
    write_json(sysdir / STATE_FILE, state)
    write_text(sysdir / STATE_MD, render_state_md(root, project, state, gate, bugs, team))
    write_text(sysdir / TOOLS_FILE, render_tools_md(project, state))
    append_changelog(
        root,
        project,
        {
            "at": now,
            "revision": 1,
            "action": "init",
            "phase": init_ui["phase"],
            "summary": "初始化系统化创作工作区",
            "note": "",
            "files": [],
            "meta": {
                "kind": kind,
                "lang": pack["code"],
                "system_dir": sysdir_name,
                "quality_mode": mode,
                "autonomy": autonomy,
                "domains": [domain["path"] for domain in domains],
                "adopted": bool(args.adopt),
                "adopted_dirs": adopted_dirs,
            },
        },
    )

    print("已初始化系统化创作工作区")
    print(f"项目：{name}（{blueprint['label']}）")
    if args.adopt:
        print(f"语言：{pack['label']}（{pack['code']}）— 接管已有内容：不修改已有文件夹名称，新建文件夹与文件沿用当前文件夹已有语言；接管/继续创作同样必须写状态快照（change/snapshot）")
    else:
        print(f"语言：{pack['label']}（{pack['code']}）— 已按首次用户语言锁定：后续新建文件夹与文件都使用该语言，用户再用其他语言发言也不更名")
    print(f"文件夹规划：{'需求定制方案（--plan）' if plan is not None else '内置参考模板修改版'}")
    print(f"根目录：{root}")
    print("文件夹：" + "、".join(domain["path"] for domain in domains))
    print(
        f"系统管理文件夹：{sysdir_name}/（state.md、rules.md、tools.md、project.json、state.json、bugs.json、team.json、changelog.jsonl）"
    )
    if adopted_dirs:
        print("已接管并登记已有文件夹：" + "、".join(adopted_dirs))
    if readme_existed:
        print("README.md 已存在，已保留原文；目录导航请以系统管理文件夹内的 rules.md 为准")
    print("下一步：先扫描可用工具并用 tool 子命令登记，随后按规则开始创作；修改文件后用 change 记录并自动验证。")
    print("高要求或大型任务：先向用户确认需求完整与资产/Token 预算，再用 workspace.py team 登记分工（详见 references/agent-team.md）。")
    return 0


# ---------------------------------------------------------------------------
# snapshot
# ---------------------------------------------------------------------------


def cmd_snapshot(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    ui = project_ui(project)

    clear_keys: set = set()
    for raw in args.clear or []:
        for token in str(raw).split(","):
            key = token.strip().lower()
            if not key:
                continue
            if key not in CLEAR_MAP:
                raise WorkspaceError(
                    f"--clear 不支持类别「{token.strip()}」；可选：{', '.join(CLEAR_MAP.keys())}"
                )
            clear_keys.add(CLEAR_MAP[key])

    for flag, state_key in LIST_FLAGS:
        if getattr(args, flag) is not None and state_key in clear_keys:
            raise WorkspaceError(f"不能同时用 --{flag} 赋值并清空该列表")

    if args.phase is not None and not one_line(args.phase):
        raise WorkspaceError("阶段不能为空")
    if args.summary is not None and not one_line(args.summary):
        raise WorkspaceError("摘要不能为空")
    if args.objective is not None and not one_line(args.objective):
        raise WorkspaceError("创作目标不能为空")

    artifact_entries = parse_artifact_specs(root, project, args.artifact)
    forgotten_artifacts: List[str] = []
    for raw in args.forget_artifact or []:
        value = str(raw).strip()
        if not value:
            continue
        posix, _target = normalize_rel(root, project, value, label="待移除产物路径")
        if posix not in forgotten_artifacts:
            forgotten_artifacts.append(posix)

    now = iso_now()
    changed: List[str] = []
    if args.phase is not None:
        phase = one_line(args.phase)
        if phase != state.get("phase"):
            state["phase"] = phase
            changed.append("phase")
    if args.status is not None and args.status != state.get("status"):
        state["status"] = args.status
        changed.append("status")
    if args.summary is not None:
        summary = one_line(args.summary)
        if summary != state.get("summary"):
            state["summary"] = summary
            changed.append("summary")

    project_dirty = False
    if args.objective is not None:
        objective = one_line(args.objective)
        if objective != project.get("objective"):
            project["objective"] = objective
            project_dirty = True
            changed.append("objective")

    for flag, state_key in LIST_FLAGS:
        values = getattr(args, flag)
        if values is not None:
            state[state_key] = clean_list(values)
            changed.append(flag)
    for state_key in clear_keys:
        state[state_key] = []
        changed.append("clear:" + state_key)

    decisions_added: List[str] = []
    for raw in args.decision or []:
        decision = one_line(raw)
        if not decision:
            continue
        existing = state.setdefault("decisions", [])
        if decision not in existing:
            existing.append(decision)
            decisions_added.append(decision)
    if decisions_added:
        changed.append("decision")

    if artifact_entries or forgotten_artifacts:
        artifacts = state.setdefault("artifacts", [])
        for posix in forgotten_artifacts:
            artifacts = [item for item in artifacts if item.get("path") != posix]
        state["artifacts"] = artifacts
        apply_artifacts(state, artifact_entries, now)
        if forgotten_artifacts:
            changed.append("forget_artifact")
        if artifact_entries:
            changed.append("artifact")

    note = one_line(args.note)
    progress_note = note or tr(project, "progress.snapshot_refresh")
    changed_files = [path for path, _ in artifact_entries] + forgotten_artifacts
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="snapshot",
        summary=progress_note,
        note=note,
        files=changed_files,
        meta={
            "changed": changed,
            "phase": state.get("phase"),
            "status": state.get("status"),
            "decisions_added": decisions_added,
            "forgotten_artifacts": forgotten_artifacts,
        },
        progress_note=progress_note,
        project_dirty=project_dirty,
        now=now,
    )
    status_label = ui["status"].get(state.get("status"), str(state.get("status")))
    print(
        f"状态快照已更新：修订 {revision} | {fmt_dt(now, project)} | 阶段「{state.get('phase', '')}」| 状态：{status_label}"
    )
    print(f"已追加变更记录：{project['system_dir']}/{CHANGELOG_FILE}")
    return 0


# ---------------------------------------------------------------------------
# 自动验证与改动记录
# ---------------------------------------------------------------------------


def run_checks(root: Path, project: Dict[str, Any]) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for chk in project.get("checks") or []:
        if not isinstance(chk, dict):
            continue
        name = one_line(chk.get("name", ""))
        command = str(chk.get("command", "")).strip()
        try:
            timeout = int(chk.get("timeout", 120))
        except Exception:  # noqa: BLE001
            timeout = 120
        status = "passed"
        exit_code: Optional[int] = None
        output = ""
        try:
            run_kwargs: Dict[str, Any] = {}
            if os.name == "nt":
                run_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.run(
                command,
                shell=True,
                cwd=str(root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                **run_kwargs,
            )
            exit_code = proc.returncode
            output = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr and proc.stderr.strip() else "")
            status = "passed" if exit_code == 0 else "failed"
        except subprocess.TimeoutExpired as exc:
            status = "timeout"
            raw_out = ""
            for chunk in (exc.stdout, exc.stderr):
                if isinstance(chunk, bytes):
                    raw_out += chunk.decode("utf-8", errors="replace")
                elif chunk:
                    raw_out += str(chunk)
            output = raw_out + f"\n[timeout after {timeout}s]"
        except OSError as exc:
            status = "failed"
            exit_code = None
            output = f"无法执行检查命令：{exc}"
        output = output.strip()
        excerpt = output[-CHECK_OUTPUT_EXCERPT:] if len(output) > CHECK_OUTPUT_EXCERPT else output
        results.append(
            {
                "name": name,
                "command": command,
                "status": status,
                "exit_code": exit_code,
                "output_excerpt": excerpt,
            }
        )
    return results


def compute_verification(
    root: Path,
    project: Dict[str, Any],
    state: Dict[str, Any],
    gate: Dict[str, Any],
    bugs: Dict[str, Any],
    *,
    source: str,
    pending_fix_ids: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """结构审计（忽略待刷新的元检查）+ 项目检查命令，返回未写入时间的验证结果。"""
    audit_res = evaluate_workspace(
        root,
        project,
        state,
        gate,
        bugs,
        pending_refresh=True,
        verification_pending=True,
        pending_fix_ids=pending_fix_ids,
    )
    sysdir = str(project.get("system_dir", ""))
    for filename in REQUIRED_MANAGEMENT_FILES:
        if not (root / sysdir / filename).is_file():
            audit_res["errors"].append(
                {"code": "E_MISSING_FILE", "message": f"缺少管理文件：{sysdir}/{filename}"}
            )
    audit_res["ok"] = not audit_res["errors"]
    checks = run_checks(root, project)
    passed = bool(audit_res["ok"]) and all(c["status"] == "passed" for c in checks)
    return {
        "at": None,
        "status": "passed" if passed else "failed",
        "source": source,
        "audit": {
            "ok": bool(audit_res["ok"]),
            "errors": audit_res["errors"],
            "warnings": audit_res["warnings"],
        },
        "checks": checks,
    }


def print_verification(verification: Dict[str, Any], project: Dict[str, Any]) -> None:
    label = _verification_label(project, verification.get("status"))
    print(f"自动验证：{label}（{fmt_dt(verification.get('at'), project)}）")
    audit_block = verification.get("audit") or {}
    errors = audit_block.get("errors") or []
    warnings = audit_block.get("warnings") or []
    print(f"结构审计：{len(errors)} 个错误，{len(warnings)} 个警告")
    for item in errors[:10]:
        print(f"  [错误] {item.get('code')}: {item.get('message')}")
    if len(errors) > 10:
        print(f"  ……另有 {len(errors) - 10} 个错误，见快照中的验证结果或重新运行 verify")
    for item in warnings[:5]:
        print(f"  [警告] {item.get('code')}: {item.get('message')}")
    checks = verification.get("checks") or []
    if not checks:
        print("项目检查：未配置（可用 workspace.py checks add 添加自动验证命令）")
        return
    for chk in checks:
        exit_code = chk.get("exit_code")
        exit_text = str(exit_code) if exit_code is not None else "-"
        print(
            f"项目检查「{chk.get('name', '')}」：{_check_status_label(project, chk.get('status'))}（exit {exit_text}）"
        )
        if chk.get("status") != "passed" and chk.get("output_excerpt"):
            print("  输出末尾：")
            for line in str(chk["output_excerpt"]).splitlines()[-12:]:
                print("    " + line)


def perform_change(
    root: Path,
    project: Dict[str, Any],
    state: Dict[str, Any],
    gate: Dict[str, Any],
    bugs: Dict[str, Any],
    *,
    summary: str,
    files_raw: Optional[List[str]] = None,
    folders_raw: Optional[List[str]] = None,
    bug_ids: Optional[List[str]] = None,
    artifacts_raw: Optional[List[str]] = None,
    note: str = "",
    action: str = "change",
    fix_text: Optional[str] = None,
) -> int:
    ui = project_ui(project)
    summary = one_line(summary)
    if not summary:
        raise WorkspaceError("--summary 不能为空：请写明改动了什么")
    if action not in ("change", "bug_fix"):
        raise WorkspaceError(f"不支持的改动动作：{action}")

    files, folders = collect_locations(root, project, files_raw, folders_raw)
    artifact_entries = parse_artifact_specs(root, project, artifacts_raw)
    for posix, _status in artifact_entries:
        top = posix.split("/")[0]
        if top in domain_paths(project) and top not in folders:
            folders.append(top)

    bug_ids_clean = clean_list(bug_ids)
    bug_map = {str(b.get("id")): b for b in bugs.get("bugs") or [] if isinstance(b, dict)}
    for bid in bug_ids_clean:
        if bid not in bug_map:
            raise WorkspaceError(f"未找到 Bug：{bid}")
        if bug_map[bid].get("status") != "open":
            raise WorkspaceError(f"Bug {bid} 当前不是未修复状态，无法再次修复")
    if not folders and not files:
        raise WorkspaceError("改动记录缺少位置：请用 --file 或 --folder 指明所在文件夹")

    verification = compute_verification(
        root, project, state, gate, bugs, source=action, pending_fix_ids=bug_ids_clean
    )
    now = iso_now()
    verification["at"] = now
    passed = verification["status"] == "passed"

    next_change_number = int(state.get("next_change_id", 1) or 1)
    change_id = f"CHG-{next_change_number:04d}"
    state["next_change_id"] = next_change_number + 1
    new_revision = int(state.get("revision", 0)) + 1

    fix_summary = one_line(fix_text) or summary
    bugs_fixed: List[str] = []
    attempted: List[str] = []
    note_clean = one_line(note)
    for bid in bug_ids_clean:
        bug = bug_map[bid]
        attempted.append(bid)
        if passed:
            fix = {
                "fixed_at": now,
                "summary": fix_summary,
                "folders": list(folders),
                "files": list(files),
                "change_id": change_id,
                "verify_status": "passed",
            }
            bug["fix"] = fix
            bug["status"] = "fixed"
            bug.setdefault("history", []).append(
                {"at": now, "event": "fixed", "change_id": change_id, "summary": fix_summary}
            )
            bugs_fixed.append(bid)
        else:
            bug.setdefault("history", []).append(
                {
                    "at": now,
                    "event": "fix_failed",
                    "change_id": change_id,
                    "summary": fix_summary,
                    "note": "automatic verification failed",
                }
            )

    change_record = {
        "id": change_id,
        "at": now,
        "revision": new_revision,
        "summary": summary,
        "folders": folders,
        "files": files,
        "bugs_attempted": attempted,
        "bugs_fixed": bugs_fixed,
        "verification": verification,
        "note": note_clean,
    }
    state.setdefault("changes", []).append(change_record)
    state["last_verification"] = verification
    apply_artifacts(state, artifact_entries, now)

    progress_key = "progress.change_passed" if passed else "progress.change_failed"
    progress_note = tr(project, progress_key, id=change_id, summary=summary)
    all_files: List[str] = []
    for item in files + [path for path, _ in artifact_entries]:
        if item not in all_files:
            all_files.append(item)
    refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action=action,
        summary=progress_note,
        note=note_clean,
        files=all_files,
        meta={
            "change_id": change_id,
            "folders": folders,
            "files": files,
            "bugs_attempted": attempted,
            "bugs_fixed": bugs_fixed,
            "verification": verification.get("status"),
            "checks": [
                {"name": c.get("name"), "status": c.get("status"), "exit_code": c.get("exit_code")}
                for c in verification.get("checks") or []
            ],
        },
        progress_note=progress_note,
        bugs_dirty=bool(attempted),
        now=now,
    )

    print(f"改动已记录：{change_id} | {fmt_dt(now, project)} | 自动验证：{_verification_label(project, verification['status'])}")
    print(f"改动内容：{summary}")
    print("所在文件夹：" + (", ".join(folders) if folders else "-"))
    print("涉及文件：" + (", ".join(files) if files else "-"))
    if attempted:
        parts = []
        for bid in attempted:
            if bid in bugs_fixed:
                parts.append(f"{bid}（{ui['state_md']['bug_fixed_mark']}）")
            else:
                parts.append(f"{bid}（{ui['state_md']['bug_failed_mark']}）")
        print("关联 Bug：" + ", ".join(parts))
    if not passed:
        print_verification(verification, project)
        print("提示：验证未通过已如实记录；修正问题后重新运行 change（或 bug fix），通过后才会登记修复时间。")
    return 0 if passed else 1


def cmd_change(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    bug_ids = clean_list(args.bug_fix)
    files_raw = list(args.file or [])
    folders_raw = list(args.folder or [])
    artifacts_raw = list(args.artifact or [])
    if not files_raw and not folders_raw and not artifacts_raw and bug_ids:
        bug_map = {str(b.get("id")): b for b in bugs.get("bugs") or [] if isinstance(b, dict)}
        for bid in bug_ids:
            bug = bug_map.get(bid)
            if not bug:
                raise WorkspaceError(f"未找到 Bug：{bid}")
            for item in bug.get("files") or []:
                if item not in files_raw:
                    files_raw.append(item)
            for item in bug.get("folders") or []:
                if item not in folders_raw:
                    folders_raw.append(item)
    return perform_change(
        root,
        project,
        state,
        gate,
        bugs,
        summary=args.summary,
        files_raw=files_raw,
        folders_raw=folders_raw,
        bug_ids=bug_ids,
        artifacts_raw=artifacts_raw,
        note=args.note,
        action="change",
    )


def cmd_verify(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    verification = compute_verification(root, project, state, gate, bugs, source="verify")
    now = iso_now()
    verification["at"] = now
    passed = verification["status"] == "passed"
    state["last_verification"] = verification
    progress_note = tr(project, "progress.verify_passed" if passed else "progress.verify_failed")
    refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="verify",
        summary=progress_note,
        note="",
        files=[],
        meta={
            "status": verification.get("status"),
            "checks": [
                {"name": c.get("name"), "status": c.get("status"), "exit_code": c.get("exit_code")}
                for c in verification.get("checks") or []
            ],
        },
        progress_note=progress_note,
        now=now,
    )
    print_verification(verification, project)
    return 0 if passed else 1


# ---------------------------------------------------------------------------
# checks（自动验证命令配置）
# ---------------------------------------------------------------------------


def cmd_checks_add(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    name = one_line(args.name)
    command = str(args.command).strip()
    if not name:
        raise WorkspaceError("--name 不能为空")
    if not command:
        raise WorkspaceError("--command 不能为空")
    try:
        timeout = int(args.timeout)
    except Exception as exc:  # noqa: BLE001
        raise WorkspaceError("--timeout 必须是正整数（秒）") from exc
    if timeout < 1 or timeout > 3600:
        raise WorkspaceError("--timeout 取值范围为 1–3600 秒")
    checks = project.setdefault("checks", [])
    entry = {"name": name, "command": command, "timeout": timeout}
    index = next((i for i, item in enumerate(checks) if item.get("name") == name), None)
    if index is None:
        checks.append(entry)
    else:
        checks[index] = entry
    progress_note = tr(project, "progress.checks_add", name=name)
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="checks_add",
        summary=progress_note,
        note=command,
        files=[f"{project['system_dir']}/{PROJECT_FILE}"],
        meta={"name": name, "command": command, "timeout": timeout},
        progress_note=progress_note,
        project_dirty=True,
    )
    print(f"自动验证检查已登记（修订 {revision}）：{name}（超时 {timeout}s）")
    print(f"命令：{command}")
    print("提示：之后每次 change / bug fix / verify 都会自动执行该命令。")
    return 0


def cmd_checks_remove(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    name = one_line(args.name)
    checks = project.setdefault("checks", [])
    index = next((i for i, item in enumerate(checks) if item.get("name") == name), None)
    if index is None:
        raise WorkspaceError(f"未找到自动验证检查：{name}")
    checks.pop(index)
    progress_note = tr(project, "progress.checks_remove", name=name)
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="checks_remove",
        summary=progress_note,
        note=name,
        files=[f"{project['system_dir']}/{PROJECT_FILE}"],
        meta={"name": name},
        progress_note=progress_note,
        project_dirty=True,
    )
    print(f"自动验证检查已移除（修订 {revision}）：{name}")
    return 0


def cmd_checks_list(args: argparse.Namespace) -> int:
    root = resolve_root(args.root)
    project = load_project(root)
    checks = project.get("checks") or []
    if not checks:
        print("尚未配置自动验证检查命令（可用 workspace.py checks add 添加）。")
        return 0
    print("自动验证检查命令：")
    for item in checks:
        print(f"- {item.get('name')}（超时 {item.get('timeout', 120)}s）：{item.get('command')}")
    return 0


# ---------------------------------------------------------------------------
# bug（Bug 清单）
# ---------------------------------------------------------------------------


def cmd_bug_add(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    title = one_line(args.title)
    if not title:
        raise WorkspaceError("--title 不能为空：请简述 Bug 问题")
    files, folders = collect_locations(root, project, args.file, args.folder)
    if not files and not folders:
        raise WorkspaceError("Bug 必须至少用 --file 或 --folder 指明位置，便于后续定位与修复")
    detail = one_line(args.detail)
    severity = one_line(args.severity)
    found_note = one_line(args.found_note)
    note = one_line(args.note)
    now = iso_now()
    if args.found_at:
        first_seen = normalize_time_arg(args.found_at)
    else:
        first_seen = now
    delta = parse_iso(first_seen).timestamp() - parse_iso(now).timestamp()
    if delta > 60:
        raise WorkspaceError(f"首次出现时间不能晚于当前时间：{args.found_at}")

    next_number = max(int(bugs.get("next_id", 1) or 1), len(bugs.get("bugs") or []) + 1)
    for item in bugs.get("bugs") or []:
        match = re.fullmatch(r"BUG-(\d+)", str(item.get("id", "")))
        if match:
            next_number = max(next_number, int(match.group(1)) + 1)
    bug_id = f"BUG-{next_number:03d}"
    bugs["next_id"] = next_number + 1
    bug = {
        "id": bug_id,
        "title": title,
        "detail": detail,
        "severity": severity,
        "status": "open",
        "first_seen": first_seen,
        "first_seen_note": found_note,
        "reported_at": now,
        "folders": folders,
        "files": files,
        "fix": None,
        "history": [
            {
                "at": now,
                "event": "opened",
                "note": note or detail or f"first seen: {first_seen}",
            }
        ],
    }
    bugs.setdefault("bugs", []).append(bug)
    progress_note = tr(
        project,
        "progress.bug_add",
        id=bug_id,
        title=title,
        first_seen=fmt_dt(first_seen, project),
    )
    refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="bug_add",
        summary=progress_note,
        note=note or detail,
        files=files,
        meta={
            "bug_id": bug_id,
            "title": title,
            "first_seen": first_seen,
            "folders": folders,
            "files": files,
        },
        progress_note=progress_note,
        bugs_dirty=True,
        now=now,
    )
    print(f"已登记未修复 Bug：{bug_id} | 首次出现：{fmt_dt(first_seen, project)} | 严重度：{severity or '-'}")
    print(f"问题：{title}")
    print("位置：" + ", ".join(folders + files))
    print("下一步：修复后用 bug fix <项目根> " + bug_id + " --fix \"修复内容\" [--file ...] 登记；自动验证通过后才会记录修复时间。")
    return 0


def cmd_bug_fix(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    bug_id = one_line(args.bug_id)
    bug = next((b for b in bugs.get("bugs") or [] if isinstance(b, dict) and b.get("id") == bug_id), None)
    if bug is None:
        raise WorkspaceError(f"未找到 Bug：{bug_id}")
    if bug.get("status") != "open":
        raise WorkspaceError(f"Bug {bug_id} 当前不是未修复状态，无需再次修复")
    fix_text = one_line(args.fix)
    if not fix_text:
        raise WorkspaceError("--fix 不能为空：请写明修复了什么")
    files_raw = list(args.file) if args.file else list(bug.get("files") or [])
    folders_raw = list(args.folder) if args.folder else list(bug.get("folders") or [])
    summary = tr(project, "fix_change_summary", id=bug_id, title=bug.get("title", ""))
    return perform_change(
        root,
        project,
        state,
        gate,
        bugs,
        summary=summary,
        files_raw=files_raw,
        folders_raw=folders_raw,
        bug_ids=[bug_id],
        artifacts_raw=[],
        note=args.note,
        action="bug_fix",
        fix_text=fix_text,
    )


def cmd_bug_reopen(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    bug_id = one_line(args.bug_id)
    bug = next((b for b in bugs.get("bugs") or [] if isinstance(b, dict) and b.get("id") == bug_id), None)
    if bug is None:
        raise WorkspaceError(f"未找到 Bug：{bug_id}")
    if bug.get("status") != "fixed":
        raise WorkspaceError(f"只有已修复的 Bug 才能重新打开：{bug_id}")
    reason = one_line(args.reason)
    if not reason:
        raise WorkspaceError("--reason 不能为空：请说明重新打开的原因")
    now = iso_now()
    bug.setdefault("history", []).append(
        {"at": now, "event": "reopened", "reason": reason, "previous_fix": copy.deepcopy(bug.get("fix"))}
    )
    bug["status"] = "open"
    bug["fix"] = None
    bug["reopened_at"] = now
    progress_note = tr(project, "progress.bug_reopen", id=bug_id, reason=reason)
    refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="bug_reopen",
        summary=progress_note,
        note=reason,
        files=list(bug.get("files") or []),
        meta={"bug_id": bug_id, "reason": reason},
        progress_note=progress_note,
        bugs_dirty=True,
        now=now,
    )
    print(f"Bug 已重新打开：{bug_id} | 原首次出现时间保留：{fmt_dt(bug.get('first_seen'), project)}")
    print(f"原因：{reason}")
    return 0


# ---------------------------------------------------------------------------
# domain add / update / mode / tool / allow-root
# ---------------------------------------------------------------------------


def cmd_domain_add(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    raw = str(args.path).strip().rstrip("/\\")
    if (
        not raw
        or raw in (".", "..")
        or "/" in raw
        or "\\" in raw
        or raw.startswith(".")
        or raw == project["system_dir"]
    ):
        raise WorkspaceError(
            f"文件夹名必须是项目根下的单个顶层文件夹名（不含路径分隔符，且不能是系统管理文件夹「{project['system_dir']}」或隐藏文件夹）"
        )
    if raw in domain_paths(project):
        raise WorkspaceError(f"文件夹「{raw}」已登记，无需重复添加")
    purpose = one_line(args.purpose)
    if not purpose:
        raise WorkspaceError("--purpose 不能为空：请说明该文件夹放什么内容")
    not_for = one_line(args.not_for) or "-"
    label = one_line(args.label) or raw
    target = root / raw
    if target.exists() and not target.is_dir():
        raise WorkspaceError(f"根目录已存在同名文件，无法创建文件夹：{raw}")
    existed = target.exists()
    target.mkdir(parents=True, exist_ok=True)
    project.setdefault("domains", []).append(
        {"path": raw, "label": label, "purpose": purpose, "not_for": not_for}
    )
    rules_ok = sync_rules_file(root, project)
    sync_readme_domains(root, project)
    progress_note = tr(project, "progress.domain_add", path=raw, purpose=purpose)
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="domain_add",
        summary=progress_note,
        note=one_line(args.note) or purpose,
        files=[raw, f"{project['system_dir']}/{PROJECT_FILE}", f"{project['system_dir']}/{RULES_FILE}"],
        meta={"path": raw, "purpose": purpose, "not_for": not_for, "existed": existed},
        progress_note=progress_note,
        project_dirty=True,
    )
    print(f"文件夹已登记：{raw}（修订 {revision}）；用途：{purpose}")
    print(f"已同步：{project['system_dir']}/project.json、state.md、changelog.jsonl" + ("、rules.md" if rules_ok else "（rules.md 缺少 AUTO 标记，未自动同步）"))
    return 0


def cmd_domain_update(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    raw = str(args.path).strip().rstrip("/\\")
    domains = project.setdefault("domains", [])
    domain = next((item for item in domains if item.get("path") == raw), None)
    if domain is None:
        raise WorkspaceError(f"文件夹「{raw}」尚未登记；新增文件夹请用 domain add")
    if args.purpose is None and args.not_for is None and args.label is None:
        raise WorkspaceError("至少指定 --purpose、--not-for 或 --label 之一")
    changed: List[str] = []
    if args.purpose is not None:
        purpose = one_line(args.purpose)
        if not purpose:
            raise WorkspaceError("--purpose 不能为空")
        if purpose != domain.get("purpose"):
            domain["purpose"] = purpose
            changed.append("purpose")
    if args.not_for is not None:
        not_for = one_line(args.not_for)
        if not not_for:
            raise WorkspaceError("--not-for 不能为空")
        if not_for != domain.get("not_for"):
            domain["not_for"] = not_for
            changed.append("not_for")
    if args.label is not None:
        label = one_line(args.label) or raw
        if label != domain.get("label"):
            domain["label"] = label
            changed.append("label")
    rules_ok = sync_rules_file(root, project)
    sync_readme_domains(root, project)
    progress_note = tr(project, "progress.domain_update", path=raw, purpose=domain.get("purpose", ""))
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="domain_update",
        summary=progress_note,
        note=one_line(args.note) or "；".join(changed) or "confirm",
        files=[raw, f"{project['system_dir']}/{PROJECT_FILE}", f"{project['system_dir']}/{RULES_FILE}"],
        meta={
            "path": raw,
            "changed": changed,
            "purpose": domain.get("purpose"),
            "not_for": domain.get("not_for"),
            "label": domain.get("label"),
        },
        progress_note=progress_note,
        project_dirty=True,
    )
    print(f"文件夹定义已更新（修订 {revision}）：{raw}")
    print(f"用途：{domain.get('purpose')}")
    print(f"边界：{domain.get('not_for')}")
    if not rules_ok:
        print(f"提示：{project['system_dir']}/rules.md 缺少 AUTO 标记区块，未能自动同步文件夹表，请手工更新。")
    return 0


def cmd_mode(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    if args.mode is None and args.autonomy is None:
        raise WorkspaceError("至少指定 --mode 或 --autonomy 之一")
    evidence = one_line(args.evidence)
    if not evidence:
        raise WorkspaceError("--evidence 不能为空：必须记录用户原话或明确授权依据")
    ui = project_ui(project)
    old_mode = project.get("quality_mode")
    old_autonomy = project.get("autonomy")
    new_mode = args.mode or old_mode
    new_autonomy = args.autonomy or old_autonomy
    project["quality_mode"] = new_mode
    project["autonomy"] = new_autonomy
    project["authorization"] = evidence
    rules_ok = sync_rules_file(root, project)
    progress_note = tr(
        project,
        "progress.mode_change",
        quality=ui["quality_short"].get(new_mode, new_mode),
        autonomy=ui["autonomy_short"].get(new_autonomy, new_autonomy),
        evidence=evidence,
    )
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="mode_change",
        summary=progress_note,
        note=evidence,
        files=[f"{project['system_dir']}/{PROJECT_FILE}", f"{project['system_dir']}/{RULES_FILE}"],
        meta={
            "old_quality_mode": old_mode,
            "new_quality_mode": new_mode,
            "old_autonomy": old_autonomy,
            "new_autonomy": new_autonomy,
            "evidence": evidence,
        },
        progress_note=progress_note,
        project_dirty=True,
    )
    print(f"授权已更新（修订 {revision}）")
    print(f"质量模式：{ui['quality_short'].get(new_mode, new_mode)}")
    print(f"自主程度：{ui['autonomy_short'].get(new_autonomy, new_autonomy)}")
    print(f"授权依据：{evidence}")
    if not rules_ok:
        print(f"提示：{project['system_dir']}/rules.md 缺少 AUTO 标记区块，未能自动同步授权区块，请手工更新。")
    return 0


def _parse_tool_spec(raw: str) -> Dict[str, str]:
    parts = [part.strip() for part in str(raw).split("|")]
    if len(parts) == 4:
        parts.append("")
    if len(parts) != 5:
        raise WorkspaceError(
            f"--add 格式错误：{raw}；应为 \"名称|类别|状态|用途|备注\"（备注可省略，文本内不要使用竖线 |）"
        )
    name, kind, status, purpose, note = parts
    if not (name and kind and status and purpose):
        raise WorkspaceError(f"--add 前四项不能为空：{raw}")
    return {"name": name, "kind": kind, "status": status, "purpose": purpose, "note": note}


def cmd_tool(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    if not args.add:
        raise WorkspaceError('至少提供一个 --add "名称|类别|状态|用途|备注"')
    parsed = [_parse_tool_spec(raw) for raw in args.add]
    scan = state.setdefault("tool_scan", {"scanned_at": None, "tools": []})
    tools: List[Dict[str, Any]] = [] if args.replace_all else list(scan.get("tools") or [])
    for item in parsed:
        index = next((i for i, tool in enumerate(tools) if tool.get("name") == item["name"]), None)
        if index is None:
            tools.append(item)
        else:
            tools[index] = item
    now = iso_now()
    scan["scanned_at"] = now
    scan["tools"] = tools
    state["tool_scan"] = scan
    write_text(sys_root(root, project) / TOOLS_FILE, render_tools_md(project, state))
    names = "、".join(item["name"] for item in parsed)
    progress_note = tr(project, "progress.tool_scan", count=len(tools), names=", ".join(t["name"] for t in tools))
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="tool_scan",
        summary=progress_note,
        note=one_line(args.note),
        files=[f"{project['system_dir']}/{TOOLS_FILE}"],
        meta={
            "registered": [item["name"] for item in parsed],
            "replace_all": bool(args.replace_all),
            "total": len(tools),
        },
        progress_note=progress_note,
        now=now,
    )
    print(f"工具清单已更新（修订 {revision}，共 {len(tools)} 项）：{names}")
    print(f"已同步：{project['system_dir']}/tools.md、state.md、changelog.jsonl")
    return 0


def cmd_allow_root(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    pattern = one_line(args.pattern)
    if not pattern or "/" in pattern or "\\" in pattern:
        raise WorkspaceError("根目录文件模式不能为空，且不能包含路径分隔符（如 package.json、*.bat）")
    reason = one_line(args.reason)
    if not reason:
        raise WorkspaceError("--reason 不能为空：请说明该根目录文件的用途")
    project.setdefault("root_files_allowed", {})[pattern] = reason
    progress_note = tr(project, "progress.allow_root", pattern=pattern, reason=reason)
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="allow_root_file",
        summary=progress_note,
        note=reason,
        files=[f"{project['system_dir']}/{PROJECT_FILE}"],
        meta={"pattern": pattern, "reason": reason},
        progress_note=progress_note,
        project_dirty=True,
    )
    print(f"已允许根目录文件模式：{pattern}（修订 {revision}）；原因：{reason}")
    return 0


# ---------------------------------------------------------------------------
# gate（素材样张闸门）
# ---------------------------------------------------------------------------


def _gate_family(gate: Dict[str, Any], family: str) -> Dict[str, Any]:
    fam = (gate.get("families") or {}).get(family)
    if fam is None:
        raise WorkspaceError(f"未找到素材族「{family}」的闸门记录；请先用 gate sample 登记样张")
    return fam


def _gate_family_name(raw: str) -> str:
    family = one_line(raw)
    if not family:
        raise WorkspaceError("--family 不能为空：请填写素材族名称，如 角色立绘、封面、UI 图标")
    return family


def cmd_gate_sample(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    ui = project_ui(project)
    family = _gate_family_name(args.family)
    posix, target = normalize_rel(root, project, args.path, must_exist=True, label="样张路径")
    if not target.is_file():
        raise WorkspaceError(f"样张路径必须是已存在的文件：{posix}")
    families = gate.setdefault("families", {})
    fam = families.get(family)
    if fam is not None and fam.get("status") not in GATE_SAMPLE_ALLOWED:
        current = ui["gate"].get(fam.get("status"), str(fam.get("status", "")))
        raise WorkspaceError(
            f"素材族「{family}」当前状态为「{current}」，不能直接生成新样张："
            "先完成自检与批准流程，或用 gate review --result fail 或 gate reset --reason 重新开始。"
        )
    now = iso_now()
    if fam is None:
        fam = {"status": "not_started", "round": 0, "history": []}
        families[family] = fam
    fam["round"] = int(fam.get("round", 0)) + 1
    fam.update(
        {
            "status": "sample_generated",
            "sample_path": posix,
            "tool": one_line(args.tool),
            "prompt": str(args.prompt or "").strip(),
            "sample_notes": one_line(args.notes),
            "generated_at": now,
            "updated_at": now,
            "last_review": None,
            "approval": None,
            "batch": None,
        }
    )
    fam.setdefault("history", []).append(
        {
            "event": "sample",
            "at": now,
            "round": fam["round"],
            "path": posix,
            "tool": fam["tool"],
            "prompt": fam["prompt"],
            "notes": fam["sample_notes"],
        }
    )
    gate["active_family"] = family
    gate["schema_version"] = 1
    progress_note = tr(project, "progress.gate_sample", family=family, round=fam["round"], path=posix)
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="gate_sample",
        summary=progress_note,
        note=one_line(args.notes),
        files=[posix],
        meta={"family": family, "round": fam["round"], "tool": fam["tool"]},
        progress_note=progress_note,
        gate_dirty=True,
        now=now,
    )
    print(f"样张已登记（修订 {revision}）：素材族「{family}」第 {fam['round']} 轮 -> {posix}")
    print(f"样张文件夹：{project.get('sample_dir')}/；下一步：自行查看样张并按需求核对，然后运行 gate review --result pass|fail --notes \"自检结论\"。")
    return 0


def cmd_gate_review(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    ui = project_ui(project)
    family = _gate_family_name(args.family)
    notes = one_line(args.notes)
    if not notes:
        raise WorkspaceError("--notes 不能为空：必须写明逐项自检结论或未通过原因")
    fam = _gate_family(gate, family)
    status = fam.get("status")
    if args.result == "pass":
        if status != "sample_generated":
            raise WorkspaceError(
                f"只有刚生成、待自检的样张才能标记通过；素材族「{family}」当前状态：{ui['gate'].get(status, status)}"
            )
    else:
        if status not in ("sample_generated", "sample_passed"):
            raise WorkspaceError(
                f"当前状态不能标记自检未通过；素材族「{family}」当前状态：{ui['gate'].get(status, status)}"
            )
    now = iso_now()
    fam["last_review"] = {"result": args.result, "notes": notes, "at": now}
    fam["status"] = "sample_passed" if args.result == "pass" else "sample_failed"
    fam["updated_at"] = now
    if args.result == "fail":
        fam["approval"] = None
        fam["batch"] = None
    fam.setdefault("history", []).append(
        {"event": "review", "at": now, "round": fam.get("round"), "result": args.result, "notes": notes}
    )
    gate["active_family"] = family
    gate["schema_version"] = 1
    passed = args.result == "pass"
    progress_note = tr(
        project,
        "progress.gate_review_pass" if passed else "progress.gate_review_fail",
        family=family,
        round=fam.get("round", 0),
        notes=notes,
    )
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="gate_review",
        summary=progress_note,
        note=notes,
        files=[fam["sample_path"]] if fam.get("sample_path") else [],
        meta={"family": family, "round": fam.get("round"), "result": args.result},
        progress_note=progress_note,
        gate_dirty=True,
        now=now,
    )
    print(f"自检结论已记录（修订 {revision}）：{'通过' if passed else '未通过'}")
    if passed:
        print(
            "下一步：按用户需求决定是否请用户查看样张。"
            "需确认模式下展示样张并取得明确同意后运行 gate approve --via user --evidence \"用户意见\"；"
            "自主模式下（用户已授权自行决定）可自行核对后运行 gate approve --via self --evidence \"自查与决定依据\"。"
        )
    else:
        print("下一步：调整后重新调用 gate sample 生成且仅生成 1 张新样张，再次自检。")
    return 0


def cmd_gate_approve(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    ui = project_ui(project)
    family = _gate_family_name(args.family)
    evidence = one_line(args.evidence)
    if not evidence:
        raise WorkspaceError("--evidence 不能为空：记录用户明确同意原话，或自主决定与自查依据")
    fam = _gate_family(gate, family)
    status = fam.get("status")
    if status != "sample_passed":
        raise WorkspaceError(
            f"只有自检通过、待批准的样张才能批准批量；素材族「{family}」当前状态：{ui['gate'].get(status, status)}"
        )
    if args.via == "self" and project.get("autonomy") != "self_direct":
        raise WorkspaceError(
            "当前自主程度为「需确认」，不能自主批准样张：请展示样张并取得用户明确同意后用 --via user；"
            "或用户已明确授予自主权时，先运行 mode --autonomy self_direct --evidence \"用户原话\" 更新授权。"
        )
    now = iso_now()
    approval = {
        "via": args.via,
        "evidence": evidence,
        "at": now,
        "round": fam.get("round"),
        "sample_path": fam.get("sample_path"),
        "autonomy_at_approval": project.get("autonomy"),
    }
    fam["approval"] = approval
    fam["status"] = "batch_authorized"
    fam["updated_at"] = now
    fam.setdefault("history", []).append(
        {"event": "approve", "at": now, "round": fam.get("round"), "via": args.via, "evidence": evidence}
    )
    gate["active_family"] = family
    gate["schema_version"] = 1
    via_label = ui["approval_user"] if args.via == "user" else ui["approval_self"]
    progress_note = tr(project, "progress.gate_approve", family=family, via=via_label, evidence=evidence)
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="gate_approve",
        summary=progress_note,
        note=evidence,
        files=[fam["sample_path"]] if fam.get("sample_path") else [],
        meta={"family": family, "round": fam.get("round"), "via": args.via, "evidence": evidence},
        progress_note=progress_note,
        gate_dirty=True,
        now=now,
    )
    print(f"批量已批准（修订 {revision}）：素材族「{family}」（{via_label}）")
    print("下一步：以获批样张为基准批量生成；完成后运行 gate batch-done --count N --checked \"抽检结论\" 登记。")
    return 0


def cmd_gate_batch_done(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    ui = project_ui(project)
    family = _gate_family_name(args.family)
    if args.count is None or args.count < 1:
        raise WorkspaceError("--count 必须是大于 0 的整数")
    checked = one_line(args.checked)
    if not checked:
        raise WorkspaceError("--checked 不能为空：必须登记批量后的抽检结论")
    fam = _gate_family(gate, family)
    status = fam.get("status")
    if status != "batch_authorized":
        raise WorkspaceError(
            f"只有已获批的素材族才能登记批量完成；素材族「{family}」当前状态：{ui['gate'].get(status, status)}"
        )
    now = iso_now()
    outputs = one_line(args.outputs)
    notes = one_line(args.notes)
    fam["batch"] = {"count": args.count, "checked": checked, "outputs": outputs, "notes": notes, "at": now}
    fam["status"] = "batch_completed"
    fam["updated_at"] = now
    fam.setdefault("history", []).append(
        {
            "event": "batch_done",
            "at": now,
            "round": fam.get("round"),
            "count": args.count,
            "checked": checked,
            "outputs": outputs,
            "notes": notes,
        }
    )
    gate["active_family"] = family
    gate["schema_version"] = 1
    progress_note = tr(project, "progress.gate_batch_done", family=family, count=args.count, checked=checked)
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="gate_batch_done",
        summary=progress_note,
        note=checked + (f"；{notes}" if notes else ""),
        files=[],
        meta={
            "family": family,
            "round": fam.get("round"),
            "count": args.count,
            "outputs": outputs,
            "checked": checked,
            "notes": notes,
        },
        progress_note=progress_note,
        gate_dirty=True,
        now=now,
    )
    print(f"批量完成已登记（修订 {revision}）：素材族「{family}」，共 {args.count} 项，抽检：{checked}")
    print("提示：如风格、需求或模型发生实质变化，须重新走样张闸门；修改了内容或批量成品后请运行 change/verify 自动验证。")
    return 0


def cmd_gate_reset(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    family = _gate_family_name(args.family)
    reason = one_line(args.reason)
    if not reason:
        raise WorkspaceError("--reason 不能为空：请说明重置或重做样张的原因")
    fam = _gate_family(gate, family)
    now = iso_now()
    fam["status"] = "sample_failed"
    fam["approval"] = None
    fam["batch"] = None
    fam["last_review"] = None
    fam["updated_at"] = now
    fam.setdefault("history", []).append({"event": "reset", "at": now, "round": fam.get("round"), "reason": reason})
    gate["active_family"] = family
    gate["schema_version"] = 1
    progress_note = tr(project, "progress.gate_reset", family=family, reason=reason)
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="gate_reset",
        summary=progress_note,
        note=reason,
        files=[],
        meta={"family": family, "round": fam.get("round"), "reason": reason},
        progress_note=progress_note,
        gate_dirty=True,
        now=now,
    )
    print(f"闸门已重置（修订 {revision}）：素材族「{family}」；下一步重新调用 gate sample 生成 1 张新样张。")
    return 0


def cmd_gate_abandon(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    family = _gate_family_name(args.family)
    reason = one_line(args.reason)
    if not reason:
        raise WorkspaceError("--reason 不能为空：请说明放弃该素材族或该方案的原因")
    fam = _gate_family(gate, family)
    if fam.get("status") == "abandoned":
        raise WorkspaceError(f"素材族「{family}」已处于放弃状态，无需重复操作")
    now = iso_now()
    fam["status"] = "abandoned"
    fam["approval"] = None
    fam["batch"] = None
    fam["updated_at"] = now
    fam.setdefault("history", []).append({"event": "abandon", "at": now, "round": fam.get("round"), "reason": reason})
    gate["active_family"] = family
    gate["schema_version"] = 1
    progress_note = tr(project, "progress.gate_abandon", family=family, reason=reason)
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="gate_abandon",
        summary=progress_note,
        note=reason,
        files=[],
        meta={"family": family, "round": fam.get("round"), "reason": reason},
        progress_note=progress_note,
        gate_dirty=True,
        now=now,
    )
    print(f"已放弃（修订 {revision}）：素材族「{family}」；如重新启用，须从 gate sample 重新出 1 张样张。")
    return 0


def cmd_gate_check(args: argparse.Namespace) -> int:
    root = resolve_root(args.root)
    project = load_project(root)
    gate = load_gate(root, project)
    family = _gate_family_name(args.family)
    fam = (gate.get("families") or {}).get(family)
    ui = project_ui(project)
    if fam is None:
        print(f"禁止批量：未找到素材族「{family}」的样张闸门记录；先执行 gate sample。")
        return 1
    status = fam.get("status")
    if status != "batch_authorized":
        print(f"禁止批量：素材族「{family}」当前状态为「{ui['gate'].get(status, status)}」，尚未获得批量批准。")
        return 1
    print(f"允许批量：素材族「{family}」第 {fam.get('round')} 轮样张已获批（{fam.get('approval', {}).get('via')}）。")
    return 0


# ---------------------------------------------------------------------------
# team（团队智能体、专属范围、任务状态快照与 Bug 派发）
# ---------------------------------------------------------------------------


TEAM_TASK_STATUSES = ("assigned", "in_progress", "review", "blocked", "changes_requested", "done")


def _path_within(child: str, parent: str) -> bool:
    child_n = str(child).replace("\\", "/").rstrip("/")
    parent_n = str(parent).replace("\\", "/").rstrip("/")
    return child_n == parent_n or child_n.startswith(parent_n + "/")


def _team_scopes_conflict(a: str, b: str) -> bool:
    return _path_within(a, b) or _path_within(b, a)


def _team_scope_list(root: Path, project: Dict[str, Any], raw_list: Any, label: str) -> List[str]:
    scopes: List[str] = []
    for raw in raw_list or []:
        text = str(raw).strip()
        if not text:
            continue
        rel, _ = normalize_rel(root, project, text, must_exist=False, label=label)
        if rel not in scopes:
            scopes.append(rel)
    return scopes


def _team_status_label(project: Dict[str, Any], status: str) -> str:
    mapping = project_ui(project)["state_md"].get("team_status") or {}
    return str(mapping.get(status, status))


def _team_require_confirmed(team: Dict[str, Any]) -> None:
    problems: List[str] = []
    if team.get("requirements_complete") is not True:
        problems.append("需求尚未向用户确认完整（team config --requirements yes）")
    if team.get("budget_confirmed") is not True:
        problems.append("可调用资产/Token 预算尚未向用户确认（team config --budget yes）")
    if problems:
        raise WorkspaceError(
            "调用团队智能体前必须先询问用户并确认："
            + "；".join(problems)
            + "。请先向用户确认需求与预算，等待明确答复后用 workspace.py team config 登记，再分配智能体与任务。"
        )


def _team_find_agent(team: Dict[str, Any], agent_id: str) -> Dict[str, Any]:
    for agent in team.get("agents") or []:
        if isinstance(agent, dict) and agent.get("id") == agent_id:
            return agent
    existing = "、".join(str(a.get("id")) for a in team.get("agents") or [] if isinstance(a, dict)) or "（尚无）"
    raise WorkspaceError(f"未找到智能体「{agent_id}」；已登记智能体：{existing}")


def _team_find_task(team: Dict[str, Any], task_id: str) -> Dict[str, Any]:
    for task in team.get("tasks") or []:
        if isinstance(task, dict) and task.get("id") == task_id:
            return task
    existing = "、".join(str(t.get("id")) for t in team.get("tasks") or [] if isinstance(t, dict)) or "（尚无）"
    raise WorkspaceError(f"未找到任务「{task_id}」；已分配任务：{existing}")


def _team_next_id(
    team: Dict[str, Any],
    prefix: str,
    seq_key: str,
    list_key: str,
    manual: Optional[str],
) -> str:
    existing = {str(item.get("id")) for item in team.get(list_key) or [] if isinstance(item, dict)}
    if manual is not None and str(manual).strip():
        candidate = one_line(manual)
        if candidate in existing:
            raise WorkspaceError(f"编号「{candidate}」已存在，请换一个编号或留空自动生成")
        return candidate
    seq = max(1, int(team.get(seq_key) or 1))
    while True:
        candidate = f"{prefix}-{seq:03d}"
        seq += 1
        if candidate not in existing:
            team[seq_key] = seq
            return candidate


def cmd_team_config(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    team = load_team(root, project)
    req = args.requirements == "yes"
    bud = args.budget == "yes"
    note = one_line(args.note)
    team["requirements_complete"] = req
    team["budget_confirmed"] = bud
    team["note"] = note
    team["budget_note"] = note
    yes = tr(project, "state_md.team_yes")
    no = tr(project, "state_md.team_no")
    progress_note = tr(
        project,
        "progress.team_config",
        requirements=yes if req else no,
        budget=yes if bud else no,
        note=note or "-",
    )
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="team_config",
        summary=progress_note,
        note=note or "team config",
        files=[f"{project['system_dir']}/{TEAM_FILE}", f"{project['system_dir']}/{STATE_MD}"],
        meta={"requirements_complete": req, "budget_confirmed": bud, "note": note},
        progress_note=progress_note,
        team=team,
        team_dirty=True,
    )
    print(f"团队配置已登记（修订 {revision}）：需求完整={yes if req else no}；预算确认={yes if bud else no}")
    if not (req and bud):
        print("提示：需求或预算尚未确认，暂不可登记智能体/任务；请先询问用户并等待明确答复，再用 team config 更新。")
    return 0


def cmd_team_agent_add(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    team = load_team(root, project)
    _team_require_confirmed(team)
    role = one_line(args.role)
    if not role:
        raise WorkspaceError("--role 不能为空：请填写该智能体的专属角色/职责")
    scopes = _team_scope_list(root, project, getattr(args, "scope", None), "智能体专属范围")
    if not scopes:
        raise WorkspaceError(
            "--scope 至少提供一个专属范围路径（项目内文件夹或文件），专属范围是写入/产出与快照归属范围，不可越权改动范围外文件"
        )
    for other in team.get("agents") or []:
        if not isinstance(other, dict):
            continue
        for other_scope in other.get("scopes") or []:
            for scope in scopes:
                if _team_scopes_conflict(scope, str(other_scope)):
                    raise WorkspaceError(
                        f"专属范围「{scope}」与智能体 {other.get('id')} 的范围「{other_scope}」重叠或嵌套；"
                        "智能体之间不得共享或包含范围（禁止越权），请拆分后再登记"
                    )
    agent_id = _team_next_id(team, "AGENT", "next_agent_seq", "agents", args.id)
    name = one_line(args.name) or role
    now = iso_now()
    agent = {
        "id": agent_id,
        "name": name,
        "role": role,
        "scopes": scopes,
        "note": one_line(args.note),
        "created_at": now,
    }
    team.setdefault("agents", []).append(agent)
    progress_note = tr(
        project,
        "progress.team_agent_add",
        agent=agent_id,
        role=role,
        scopes=", ".join(scopes),
    )
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="team_agent_add",
        summary=progress_note,
        note=one_line(args.note) or role,
        files=[f"{project['system_dir']}/{TEAM_FILE}", f"{project['system_dir']}/{STATE_MD}"],
        meta={"agent": agent},
        progress_note=progress_note,
        team=team,
        team_dirty=True,
    )
    print(f"智能体已登记（修订 {revision}）：{agent_id}（{name} / {role}）")
    print(f"专属范围（不可越权）：{', '.join(scopes)}")
    missing = [s for s in scopes if not root.joinpath(*Path(s).parts).exists()]
    if missing:
        print("提示：以下范围路径暂不存在，可稍后创建：" + "、".join(missing))
    return 0


def cmd_team_task_add(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    team = load_team(root, project)
    _team_require_confirmed(team)
    title = one_line(args.title)
    if not title:
        raise WorkspaceError("--title 不能为空：请写明任务内容与验收标准")
    agent = _team_find_agent(team, one_line(args.agent))
    agent_scopes = [str(s) for s in agent.get("scopes") or []]
    if args.scope:
        scopes = _team_scope_list(root, project, args.scope, "任务范围")
        for scope in scopes:
            if not any(_path_within(scope, a_scope) for a_scope in agent_scopes):
                raise WorkspaceError(
                    f"越权：任务范围「{scope}」超出智能体 {agent['id']} 的专属范围（{', '.join(agent_scopes)}）；"
                    "请调整任务范围或先更新智能体分工"
                )
    else:
        scopes = list(agent_scopes)
    task_id = _team_next_id(team, "TASK", "next_task_seq", "tasks", args.id)
    now = iso_now()
    task = {
        "id": task_id,
        "title": title,
        "agent_id": agent["id"],
        "scope": scopes,
        "status": "assigned",
        "note": one_line(args.note),
        "created_at": now,
        "updated_at": now,
        "snapshots": [],
        "status_log": [{"at": now, "status": "assigned", "note": one_line(args.note) or "assigned"}],
    }
    team.setdefault("tasks", []).append(task)
    progress_note = tr(
        project,
        "progress.team_task_add",
        id=task_id,
        title=title,
        agent=agent["id"],
        scopes=", ".join(scopes),
    )
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="team_task_add",
        summary=progress_note,
        note=one_line(args.note) or title,
        files=[f"{project['system_dir']}/{TEAM_FILE}", f"{project['system_dir']}/{STATE_MD}"],
        meta={"task": task},
        progress_note=progress_note,
        team=team,
        team_dirty=True,
    )
    print(f"任务已分配给专属智能体（原负责智能体，修订 {revision}）：{task_id}「{title}」→ {agent['id']}")
    print(f"任务范围（不得超出该智能体专属范围）：{', '.join(scopes)}")
    print("主代理负责策划、审核、传话协调与拼接，不代替专属智能体改动该任务；不满意时用 team task status --status changes_requested 发回原负责智能体重新设计或修改，由负责智能体用 team snapshot 提交状态快照并同步到 state.md。")
    return 0


def cmd_team_snapshot(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    team = load_team(root, project)
    task = _team_find_task(team, one_line(args.task_id))
    agent_id = one_line(args.agent)
    if agent_id != task.get("agent_id"):
        raise WorkspaceError(
            f"越权：任务 {task['id']} 归属智能体 {task.get('agent_id')}，{agent_id or '（空）'} 不能查看或写入该任务的状态快照"
        )
    agent = _team_find_agent(team, agent_id)
    agent_scopes = [str(s) for s in agent.get("scopes") or []]
    summary = one_line(args.summary)
    if not summary:
        raise WorkspaceError("--summary 不能为空：请写明本任务当前进展/产出/结论")
    files = _team_scope_list(root, project, getattr(args, "file", None), "状态快照文件")
    for rel in files:
        if not any(_path_within(rel, a_scope) for a_scope in agent_scopes):
            raise WorkspaceError(
                f"越权：文件「{rel}」不在智能体 {agent_id} 的专属范围（{', '.join(agent_scopes)}）内，不能写入或登记；"
                "请仅登记自己范围内的文件"
            )
    status = args.status
    if status:
        if status not in TEAM_TASK_STATUSES:
            raise WorkspaceError(f"任务状态非法：{status}；可选：{', '.join(TEAM_TASK_STATUSES)}")
    else:
        current = task.get("status")
        if one_line(args.blocker):
            status = "blocked"
        elif current in ("assigned", "review", "changes_requested"):
            status = "in_progress"
        else:
            status = current or "in_progress"
    now = iso_now()
    snap = {
        "at": now,
        "agent_id": agent_id,
        "status": status,
        "summary": summary,
        "files": files,
        "next": one_line(args.next),
        "blocker": one_line(args.blocker),
    }
    task.setdefault("snapshots", []).append(snap)
    task["updated_at"] = now
    if status != task.get("status"):
        task["status"] = status
        task.setdefault("status_log", []).append({"at": now, "status": status, "note": summary})
    progress_note = tr(project, "progress.team_snapshot", agent=agent_id, task=task["id"], summary=summary)
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="team_snapshot",
        summary=progress_note,
        note=one_line(args.blocker) or one_line(args.next) or summary,
        files=[f"{project['system_dir']}/{TEAM_FILE}", f"{project['system_dir']}/{STATE_MD}"] + files,
        meta={"task_id": task["id"], "agent_id": agent_id, "status": status, "snapshot": snap},
        progress_note=progress_note,
        team=team,
        team_dirty=True,
    )
    print(
        f"任务状态快照已登记并同步到 state.md（修订 {revision}）：{task['id']} ← {agent_id} "
        f"[{_team_status_label(project, status)}]"
    )
    print(f"摘要：{summary}")
    return 0


def cmd_team_task_status(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    team = load_team(root, project)
    task = _team_find_task(team, one_line(args.task_id))
    status = args.status
    if status not in TEAM_TASK_STATUSES:
        raise WorkspaceError(f"任务状态非法：{status}；可选：{', '.join(TEAM_TASK_STATUSES)}")
    note = one_line(args.note)
    if status in ("changes_requested", "blocked", "done") and not note:
        raise WorkspaceError(f"将任务状态设为 {status} 时必须用 --note 写明审核意见/阻塞原因/完成依据")
    now = iso_now()
    task["status"] = status
    task["updated_at"] = now
    task.setdefault("status_log", []).append({"at": now, "status": status, "note": note or "-"})
    label = _team_status_label(project, status)
    progress_note = tr(project, "progress.team_task_status", id=task["id"], status=label, note=note or "-")
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="team_task_status",
        summary=progress_note,
        note=note or status,
        files=[f"{project['system_dir']}/{TEAM_FILE}", f"{project['system_dir']}/{STATE_MD}"],
        meta={"task_id": task["id"], "status": status, "note": note},
        progress_note=progress_note,
        team=team,
        team_dirty=True,
    )
    print(f"任务状态已更新并同步到 state.md（修订 {revision}）：{task['id']} → {label}")
    print(f"主代理请把该状态快照发给对应智能体 {task.get('agent_id')}：{note or '-'}")
    return 0


def cmd_team_bug_assign(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    team = load_team(root, project)
    bug_id = one_line(args.bug_id)
    bug = next(
        (b for b in bugs.get("bugs") or [] if isinstance(b, dict) and str(b.get("id")) == bug_id),
        None,
    )
    if bug is None:
        raise WorkspaceError(f"未找到 Bug「{bug_id}」；请先用 bug add 登记，再派发给专属智能体")
    if bug.get("status") != "open":
        raise WorkspaceError(f"Bug {bug_id} 已修复，无需派发；如问题复现请先用 bug reopen 重新打开")
    agent = _team_find_agent(team, one_line(args.agent))
    task_id = one_line(args.task)
    if task_id:
        task = _team_find_task(team, task_id)
        if task.get("agent_id") != agent["id"]:
            raise WorkspaceError(
                f"越权：任务 {task_id} 归属智能体 {task.get('agent_id')}，不能派给 {agent['id']}"
            )
    bug_files = [str(f) for f in bug.get("files") or []]
    bug_folders = [str(f).strip("/") for f in bug.get("folders") or []]
    agent_scopes = [str(s) for s in agent.get("scopes") or []]
    scope_targets = list(dict.fromkeys(bug_files + bug_folders))
    if scope_targets:
        out_of_scope = [
            t for t in scope_targets if not any(_path_within(t, a_scope) for a_scope in agent_scopes)
        ]
        if out_of_scope:
            raise WorkspaceError(
                f"越权：Bug {bug_id} 涉及的位置不在智能体 {agent['id']} 的专属范围（{', '.join(agent_scopes)}）内："
                f"{', '.join(out_of_scope)}；请派给负责该范围的智能体"
            )
    now = iso_now()
    route = {
        "bug_id": bug_id,
        "agent_id": agent["id"],
        "task_id": task_id,
        "note": one_line(args.note),
        "at": now,
    }
    team.setdefault("bug_routes", []).append(route)
    bug["assignee"] = agent["id"]
    bug["task_id"] = task_id
    progress_note = tr(project, "progress.team_bug_assign", bug=bug_id, agent=agent["id"], task=task_id or "-")
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="team_bug_assign",
        summary=progress_note,
        note=one_line(args.note) or one_line(bug.get("title", "")) or bug_id,
        files=[
            f"{project['system_dir']}/{BUGS_FILE}",
            f"{project['system_dir']}/{TEAM_FILE}",
            f"{project['system_dir']}/{STATE_MD}",
        ],
        meta={"route": route},
        progress_note=progress_note,
        team=team,
        team_dirty=True,
        bugs_dirty=True,
    )
    print(
        f"Bug 已派发给专属智能体（修订 {revision}）：{bug_id} → {agent['id']}"
        + (f"（任务 {task_id}）" if task_id else "")
    )
    return 0


def cmd_team_status(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    team = load_team(root, project)
    if args.json_output:
        print(json.dumps(team, ensure_ascii=False, indent=2))
        return 0
    sm = project_ui(project)["state_md"]
    yes_no = {True: sm["team_yes"], False: sm["team_no"], None: "-"}
    print(f"团队配置：{sm['team_requirements']}={yes_no.get(team.get('requirements_complete'), '-')}；{sm['team_budget']}={yes_no.get(team.get('budget_confirmed'), '-')}")
    note = one_line(team.get("budget_note", ""))
    if note:
        print(f"{sm['team_budget_note']}：{note}")
    agents = [a for a in team.get("agents") or [] if isinstance(a, dict)]
    print(f"\n[{sm['team_agents']}]")
    if agents:
        for agent in agents:
            name = one_line(agent.get("name", ""))
            who = f"{agent.get('id')} — {name}" if name and name != agent.get("id") else str(agent.get("id"))
            print(f"- {who} | {agent.get('role', '')} | {', '.join(agent.get('scopes') or [])}")
    else:
        print(sm["team_none"])
    tasks = [t for t in team.get("tasks") or [] if isinstance(t, dict)]
    print(f"\n[{sm['team_tasks']}]")
    if tasks:
        for task in tasks:
            snaps = [s for s in task.get("snapshots") or [] if isinstance(s, dict)]
            latest = snaps[-1] if snaps else None
            snap_text = (
                f"{fmt_dt(latest.get('at'), project)} {latest.get('summary', '')}" if latest else "-"
            )
            print(
                f"- {task.get('id')} | {task.get('title', '')} | {task.get('agent_id', '')} | "
                f"{_team_status_label(project, str(task.get('status', '')))} | {snap_text}"
            )
            print(f"  范围：{', '.join(task.get('scope') or [])}")
    else:
        print(sm["team_task_none"])
    routes = [r for r in team.get("bug_routes") or [] if isinstance(r, dict)]
    print(f"\n[{sm['team_bug_routes']}]")
    if routes:
        for route in routes:
            print(
                f"- {route.get('bug_id')} → {route.get('agent_id')}"
                + (f" ({route.get('task_id')})" if route.get("task_id") else "")
                + (f" — {route.get('note')}" if route.get("note") else "")
            )
    else:
        print(sm["team_bug_none"])
    return 0


# ---------------------------------------------------------------------------
# cleanup（交付阶段清理：先询问用户确认 → 压缩/分卷 → 移入回收站）
# ---------------------------------------------------------------------------


def _move_to_recycle_bin(paths: List[Path]) -> None:
    if os.name != "nt":
        raise WorkspaceError("当前系统不支持移入回收站（仅 Windows 支持）；为避免永久删除，已停止清理，目标文件未被删除")
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", ctypes.c_ushort),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p),
            ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    FO_DELETE = 3
    FOF_ALLOWUNDO = 0x40
    FOF_NOCONFIRMATION = 0x10
    FOF_SILENT = 0x4
    FOF_NOERRORUI = 0x400
    for path in paths:
        if not path.exists():
            continue
        buf = str(path.resolve()) + "\0\0"
        op = SHFILEOPSTRUCTW()
        op.hwnd = None
        op.wFunc = FO_DELETE
        op.pFrom = buf
        op.pTo = None
        op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI
        result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        if result != 0 or op.fAnyOperationsAborted:
            raise WorkspaceError(
                f"移入回收站失败（SHFileOperation 返回 {result}，中止={bool(op.fAnyOperationsAborted)}）：{path}；"
                "已生成的压缩包保留，目标文件未被永久删除"
            )


def _write_cleanup_archives(
    files: List[Tuple[str, Path, int]],
    archive_path: Path,
    part_size_mb: int,
) -> List[Tuple[Path, List[str]]]:
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    limit = part_size_mb * 1024 * 1024 if part_size_mb and part_size_mb > 0 else 0
    parts: List[Tuple[Path, List[str]]] = []
    if limit <= 0:
        names = [item[0] for item in files]
        with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for arcname, src, _size in files:
                zf.write(src, arcname)
        parts.append((archive_path, names))
    else:
        stem = archive_path.stem
        suffix = archive_path.suffix
        state: Dict[str, Any] = {"zf": None, "path": None, "names": [], "index": 0}

        def open_part() -> None:
            state["index"] += 1
            part_path = archive_path.with_name(f"{stem}_part{state['index']:02d}{suffix}")
            if part_path.exists():
                raise WorkspaceError(f"分卷文件已存在：{part_path.name}")
            state["zf"] = zipfile.ZipFile(part_path, "w", zipfile.ZIP_DEFLATED)
            state["path"] = part_path
            state["names"] = []

        def close_part() -> None:
            if state["zf"] is not None:
                state["zf"].close()
                state["zf"] = None
                parts.append((state["path"], list(state["names"])))

        open_part()
        try:
            for arcname, src, size in files:
                zf = state["zf"]
                current_size = zf.fp.tell() if zf is not None and zf.fp is not None else 0
                if state["names"] and current_size + size > limit:
                    close_part()
                    open_part()
                state["zf"].write(src, arcname)
                state["names"].append(arcname)
        finally:
            close_part()
    for part_path, names in parts:
        if not part_path.is_file():
            raise WorkspaceError(f"压缩包未生成：{part_path}")
        with zipfile.ZipFile(part_path) as check:
            bad = check.testzip()
            if bad is not None:
                raise WorkspaceError(f"压缩包校验失败（{part_path.name}）：{bad}")
            if sorted(check.namelist()) != sorted(names):
                raise WorkspaceError(f"压缩包内容清单不一致：{part_path.name}")
    return parts


def _resolve_cleanup_targets(
    root: Path,
    project: Dict[str, Any],
    raw_targets: List[str],
) -> List[Tuple[str, Path]]:
    selected: List[Tuple[str, Path]] = []
    registered = set(domain_paths(project))
    for raw in raw_targets:
        rel, target = normalize_rel(root, project, raw, must_exist=True, label="清理目标")
        if rel == README_FILE:
            raise WorkspaceError("清理目标不能是项目入口 README.md")
        if rel in registered:
            raise WorkspaceError(
                f"清理目标不能是已登记的顶层内容文件夹：{rel}；文件夹结构由 domain 管理，请只清理其中的碎片/测试文件"
            )
        selected.append((rel, target))
    selected.sort(key=lambda item: len(Path(item[0]).parts))
    deduped: List[Tuple[str, Path]] = []
    for rel, target in selected:
        if any(_path_within(rel, parent_rel) for parent_rel, _ in deduped):
            continue
        deduped.append((rel, target))
    return deduped


def cmd_cleanup(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    targets = _resolve_cleanup_targets(root, project, list(args.target or []))
    if not targets:
        raise WorkspaceError("请用 --target 指定要清理的碎片/临时/测试文件或文件夹（项目内相对路径）")
    files: List[Tuple[str, Path, int]] = []
    for rel, target in targets:
        if target.is_dir():
            for path in sorted(target.rglob("*")):
                if path.is_file() and not path.is_symlink():
                    arcname = path.relative_to(root).as_posix()
                    files.append((arcname, path, path.stat().st_size))
        elif target.is_file():
            files.append((rel, target, target.stat().st_size))
    if not files:
        raise WorkspaceError("清理目标中没有可归档的文件（不存在或为空文件夹）")
    total_size = sum(item[2] for item in files)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    sysdir = project["system_dir"]
    if args.archive:
        raw_archive = str(args.archive).strip().replace("\\", "/")
        candidate = Path(raw_archive)
        if candidate.is_absolute() or candidate.drive:
            try:
                rel_archive = candidate.resolve().relative_to(root).as_posix()
            except ValueError as exc:
                raise WorkspaceError(f"压缩包路径必须位于项目根目录内：{args.archive}") from exc
        else:
            parts = [p for p in Path(os.path.normpath(raw_archive)).parts if p not in ("", ".")]
            if not parts or any(p == ".." for p in parts):
                raise WorkspaceError(f"压缩包路径非法：{args.archive}")
            rel_archive = "/".join(parts)
        if not rel_archive.lower().endswith(".zip"):
            raise WorkspaceError("压缩包必须使用 .zip 扩展名")
        top = rel_archive.split("/")[0]
        if rel_archive.count("/") == 0 or top not in ([sysdir] + domain_paths(project)):
            raise WorkspaceError(
                f"压缩包应放在系统管理文件夹 {sysdir}/cleanup/ 或已登记的内容文件夹内，避免根目录散落文件：{args.archive}"
            )
        archive_path = root.joinpath(*rel_archive.split("/"))
    else:
        rel_archive = f"{sysdir}/cleanup/cleanup_{stamp}.zip"
        archive_path = root.joinpath(*rel_archive.split("/"))
    for rel, _target in targets:
        if _path_within(rel_archive, rel):
            raise WorkspaceError(f"压缩包不能放在待清理目标内：{rel_archive}")
    if archive_path.exists():
        raise WorkspaceError(f"压缩包已存在：{rel_archive}；请换一个 --archive 名称")
    if args.part_size_mb is not None and int(args.part_size_mb) < 0:
        raise WorkspaceError("--part-size-mb 不能为负数（0 表示不分卷）")
    part_mb = int(args.part_size_mb or 0)

    if args.dry_run:
        print(f"[预演] 将清理 {len(files)} 个文件，共 {total_size} 字节：")
        for rel, _target in targets:
            print(f"- 目标：{rel}")
        for arcname, _src, size in files[:50]:
            print(f"    {arcname}（{size} 字节）")
        if len(files) > 50:
            print(f"    ……另有 {len(files) - 50} 个文件未列出")
        print(f"[预演] 压缩包位置：{rel_archive}" + (f"（按 {part_mb} MB 分卷）" if part_mb else ""))
        print("尚未执行清理：必须先询问用户并获得明确同意，再用 --confirm-user \"<用户确认原话>\" 运行；用户长时间未回复则不清理。")
        return 0

    confirm = one_line(args.confirm_user)
    if not confirm:
        raise WorkspaceError(
            "清理前必须先询问用户并取得明确同意。请向用户提问类似「是否清理本次产生的碎片/临时/测试文件？"
            "清理方式：先压缩为一个压缩包（过大则分卷），再移入回收站」（建议在任务开始时就把是否清理一并问清并记录答复），"
            "用户明确同意后用 --confirm-user \"<用户确认原话>\" 重新运行；用户长时间未回复则不要清理。"
        )

    if os.name != "nt":
        raise WorkspaceError(
            "当前系统不支持移入回收站（仅 Windows 支持）；为避免误删，已中止清理：未生成压缩包、未改动任何文件"
        )
    parts = _write_cleanup_archives(files, archive_path, part_mb)
    part_names = [part_path.relative_to(root).as_posix() for part_path, _names in parts]
    _move_to_recycle_bin([target for _rel, target in targets])

    removed_artifacts: List[str] = []
    kept_artifacts: List[Any] = []
    for item in state.get("artifacts") or []:
        if isinstance(item, dict) and isinstance(item.get("path"), str):
            artifact_path = str(item.get("path")).replace("\\", "/")
            if any(_path_within(artifact_path, rel) for rel, _ in targets):
                removed_artifacts.append(artifact_path)
                continue
        kept_artifacts.append(item)
    state["artifacts"] = kept_artifacts

    ui = project_ui(project)
    summary_template = ui.get("cleanup_summary")
    if isinstance(summary_template, str) and summary_template.strip():
        summary_text = summary_template.format(
            count=len(files), parts=len(parts), archives=", ".join(part_names)
        )
    elif str(project.get("lang", "")).lower().startswith("zh"):
        summary_text = (
            f"清理 {len(files)} 个碎片/测试文件：已压缩为 {len(parts)} 个压缩包（{', '.join(part_names)}）并移入回收站"
        )
    else:
        summary_text = (
            f"Cleaned {len(files)} fragment/test file(s): archived into {len(parts)} zip part(s) "
            f"({', '.join(part_names)}) and moved to the Recycle Bin"
        )
    revision, _ = refresh(
        root,
        project,
        state,
        gate,
        bugs,
        action="cleanup",
        summary=summary_text,
        note=confirm,
        files=part_names,
        meta={
            "targets": [rel for rel, _ in targets],
            "files": [arcname for arcname, _src, _size in files],
            "total_bytes": total_size,
            "archives": part_names,
            "confirm_user": confirm,
            "removed_artifacts": removed_artifacts,
        },
        progress_note=summary_text,
    )
    print(f"清理完成（修订 {revision}）：{len(files)} 个文件已压缩并移入回收站，共 {total_size} 字节")
    for part_path, names in parts:
        print(f"- 压缩包：{part_path.relative_to(root).as_posix()}（{len(names)} 个条目）")
    print("回收站：目标已移入系统回收站，可恢复；压缩包保留在项目内。")
    if removed_artifacts:
        print("已同步移除失效的产物登记：" + "、".join(removed_artifacts))
    return 0


# ---------------------------------------------------------------------------
# locate（按关键词定位文件、改动、Bug 与检查）
# ---------------------------------------------------------------------------


def cmd_locate(args: argparse.Namespace) -> int:
    root, project, state, gate, bugs = load_workspace(args.root)
    terms = [one_line(t) for t in args.terms if one_line(t)]
    if not terms:
        raise WorkspaceError("请提供至少一个关键词，例如 workspace.py locate <项目根> 第二章 时间线")
    terms_cf = [t.casefold() for t in terms]
    limit = max(1, int(args.limit))

    def matches(*values: Any) -> bool:
        hay = " ".join(one_line(v) for v in values if v is not None).casefold()
        return all(term in hay for term in terms_cf)

    artifacts = {
        str(item.get("path")): one_line(item.get("status", ""))
        for item in state.get("artifacts") or []
        if isinstance(item, dict)
    }
    all_bugs = [b for b in bugs.get("bugs") or [] if isinstance(b, dict)]
    open_bugs = [b for b in all_bugs if b.get("status") == "open"]
    all_changes = [c for c in state.get("changes") or [] if isinstance(c, dict)]
    content_files = collect_content_files(root, project)

    file_results: List[Dict[str, Any]] = []
    for item in content_files:
        rel = item["path"]
        related_bugs = [b for b in open_bugs if rel in (b.get("files") or [])]
        related_all = [
            b
            for b in all_bugs
            if rel in (b.get("files") or [])
            or (isinstance(b.get("fix"), dict) and rel in (b["fix"].get("files") or []))
        ]
        bug_text = " ".join(
            f"{b.get('title', '')} {b.get('detail', '')} {(b.get('fix') or {}).get('summary', '') if isinstance(b.get('fix'), dict) else ''}"
            for b in related_all
        )
        last_change = next((c for c in reversed(all_changes) if rel in (c.get("files") or [])), None)
        if not matches(rel, artifacts.get(rel, ""), bug_text, (last_change or {}).get("summary", "")):
            continue
        file_results.append(
            {
                "path": rel,
                "folder": item["folder"],
                "mtime": item["mtime"],
                "mtime_text": fmt_mtime(item["mtime"], project),
                "artifact_status": artifacts.get(rel, ""),
                "open_bugs": [str(b.get("id")) for b in related_bugs],
                "last_change": (
                    {
                        "id": last_change.get("id"),
                        "at": last_change.get("at"),
                        "summary": last_change.get("summary"),
                        "verification": (last_change.get("verification") or {}).get("status"),
                    }
                    if last_change
                    else None
                ),
            }
        )

    folder_results: List[Dict[str, Any]] = []
    files_by_folder: Dict[str, int] = {}
    for item in content_files:
        files_by_folder[item["folder"]] = files_by_folder.get(item["folder"], 0) + 1
    for domain in project.get("domains") or []:
        path = str(domain.get("path", ""))
        purpose = fill_placeholders(domain.get("purpose", ""), project)
        not_for = fill_placeholders(domain.get("not_for", ""), project)
        if matches(path, domain.get("label", ""), purpose, not_for):
            folder_results.append(
                {"path": path, "purpose": purpose, "not_for": not_for, "file_count": files_by_folder.get(path, 0)}
            )
    sysdir = project["system_dir"]
    if matches(sysdir, "系统管理 system"):
        folder_results.append(
            {
                "path": sysdir,
                "purpose": "系统管理文件夹：快照、规则、工具、Bug、改动留痕、样张闸门",
                "not_for": "作品内容",
                "file_count": len([p for p in (root / sysdir).iterdir() if p.is_file()]) if (root / sysdir).is_dir() else 0,
            }
        )

    change_results: List[Dict[str, Any]] = []
    for change in all_changes:
        if not matches(
            change.get("id"),
            change.get("summary"),
            change.get("note"),
            " ".join(change.get("folders") or []),
            " ".join(change.get("files") or []),
            " ".join(change.get("bugs_attempted") or []),
        ):
            continue
        ver = change.get("verification") or {}
        change_results.append(
            {
                "id": change.get("id"),
                "at": change.get("at"),
                "summary": change.get("summary"),
                "folders": change.get("folders") or [],
                "files": change.get("files") or [],
                "verification": ver.get("status"),
                "bugs_attempted": change.get("bugs_attempted") or [],
                "bugs_fixed": change.get("bugs_fixed") or [],
                "note": change.get("note") or "",
            }
        )
    change_results.sort(key=lambda c: int(c.get("revision") or 0), reverse=True)

    bug_results: List[Dict[str, Any]] = []
    for bug in all_bugs:
        fix = bug.get("fix") if isinstance(bug.get("fix"), dict) else {}
        if not matches(
            bug.get("id"),
            bug.get("title"),
            bug.get("detail"),
            bug.get("severity"),
            " ".join(bug.get("folders") or []),
            " ".join(bug.get("files") or []),
            fix.get("summary"),
            bug.get("first_seen_note"),
        ):
            continue
        bug_results.append(bug)

    check_results = [
        c for c in project.get("checks") or [] if isinstance(c, dict) and matches(c.get("name"), c.get("command"))
    ]
    decision_results = [d for d in state.get("decisions") or [] if matches(d)]

    team = load_team(root, project)
    agent_results = [
        a
        for a in team.get("agents") or []
        if isinstance(a, dict)
        and matches(a.get("id"), a.get("name"), a.get("role"), " ".join(a.get("scopes") or []), a.get("note"))
    ]
    task_results: List[Dict[str, Any]] = []
    for task in team.get("tasks") or []:
        if not isinstance(task, dict):
            continue
        snaps = [s for s in task.get("snapshots") or [] if isinstance(s, dict)]
        snap_text = " ".join(
            f"{s.get('summary', '')} {s.get('next', '')} {s.get('blocker', '')} {' '.join(s.get('files') or [])}"
            for s in snaps[-5:]
        )
        if not matches(
            task.get("id"),
            task.get("title"),
            task.get("agent_id"),
            task.get("note"),
            _team_status_label(project, str(task.get("status", ""))),
            " ".join(task.get("scope") or []),
            snap_text,
        ):
            continue
        latest = snaps[-1] if snaps else None
        task_results.append(
            {
                "id": task.get("id"),
                "title": task.get("title"),
                "agent_id": task.get("agent_id"),
                "status": task.get("status"),
                "scope": task.get("scope") or [],
                "created_at": task.get("created_at"),
                "latest_snapshot": latest,
            }
        )

    payload = {
        "terms": terms,
        "files": file_results,
        "folders": folder_results,
        "changes": change_results,
        "bugs": bug_results,
        "checks": check_results,
        "decisions": decision_results,
        "agents": agent_results,
        "tasks": task_results,
    }
    if args.json_output:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if not any(
        (file_results, folder_results, change_results, bug_results, check_results, decision_results, agent_results, task_results)
    ):
        print(f"未找到与「{' '.join(terms)}」匹配的文件、文件夹、改动、Bug、检查、智能体或任务。可减少关键词或检查拼写。")
        return 0

    def truncate(rows: List[Any]) -> Tuple[List[Any], int]:
        return rows[:limit], max(0, len(rows) - limit)

    print(f"定位关键词：{' / '.join(terms)}")
    if folder_results:
        shown, rest = truncate(folder_results)
        print("\n[相关文件夹]")
        for item in shown:
            print(f"- {item['path']} — {item['purpose']}（{item['file_count']} 个文件；不放：{item['not_for']}）")
        if rest:
            print(f"  ……另有 {rest} 个匹配文件夹未显示")
    if file_results:
        shown, rest = truncate(file_results)
        print("\n[相关文件]")
        for item in shown:
            lc = item["last_change"]
            lc_text = (
                f"{lc['id']}（{_verification_label(project, lc['verification'])}）" if lc else "-"
            )
            open_text = ", ".join(item["open_bugs"]) or "-"
            print(
                f"- {item['path']} | 最后修改：{item['mtime_text']} | 登记：{item['artifact_status'] or '-'} | 未修复 Bug：{open_text} | 最近改动：{lc_text}"
            )
        if rest:
            print(f"  ……另有 {rest} 个匹配文件未显示（可用 --limit 提高上限）")
    if change_results:
        shown, rest = truncate(change_results)
        print("\n[相关改动]")
        for ch in shown:
            fixed = ", ".join(ch["bugs_fixed"]) or "-"
            print(
                f"- {ch['id']} | {fmt_dt(ch['at'], project)} | {ch['summary']} | 文件夹：{', '.join(ch['folders']) or '-'} | 文件：{', '.join(ch['files']) or '-'} | 验证：{_verification_label(project, ch['verification'])} | 修复 Bug：{fixed}"
            )
            if ch.get("note"):
                print(f"  备注：{ch['note']}")
        if rest:
            print(f"  ……另有 {rest} 条匹配改动未显示")
    if bug_results:
        shown, rest = truncate(bug_results)
        print("\n[相关 Bug]")
        for bug in shown:
            fix = bug.get("fix") if isinstance(bug.get("fix"), dict) else None
            where = ", ".join(list(bug.get("folders") or []) + list(bug.get("files") or [])) or "-"
            if bug.get("status") == "fixed" and fix:
                print(
                    f"- [已修复] {bug['id']} | {bug.get('title', '')} | 首次出现：{fmt_dt(bug.get('first_seen'), project)} | 修复时间：{fmt_dt(fix.get('fixed_at'), project)} | 修复内容：{fix.get('summary', '')} | 位置：{where}"
                )
            else:
                print(
                    f"- [未修复] {bug['id']} | {bug.get('title', '')} | 首次出现：{fmt_dt(bug.get('first_seen'), project)} | 严重度：{bug.get('severity') or '-'} | 位置：{where}"
                )
        if rest:
            print(f"  ……另有 {rest} 个匹配 Bug 未显示")
    if check_results:
        shown, rest = truncate(check_results)
        print("\n[相关自动验证检查]")
        for item in shown:
            print(f"- {item.get('name')}（超时 {item.get('timeout', 120)}s）：{item.get('command')}")
        if rest:
            print(f"  ……另有 {rest} 项未显示")
    if decision_results:
        shown, rest = truncate(decision_results)
        print("\n[相关关键决策]")
        for item in shown:
            print(f"- {item}")
        if rest:
            print(f"  ……另有 {rest} 条未显示")
    if agent_results:
        shown, rest = truncate(agent_results)
        print("\n[相关团队智能体]")
        for agent in shown:
            name = one_line(agent.get("name", ""))
            who = f"{agent.get('id')} — {name}" if name and name != agent.get("id") else str(agent.get("id"))
            print(
                f"- {who} | 角色：{agent.get('role', '') or '-'} | 专属范围：{', '.join(agent.get('scopes') or []) or '-'}"
            )
        if rest:
            print(f"  ……另有 {rest} 个智能体未显示")
    if task_results:
        shown, rest = truncate(task_results)
        print("\n[相关团队任务]")
        for task in shown:
            latest = task.get("latest_snapshot") or {}
            snap_text = f"{latest.get('summary', '')}" if latest else "-"
            print(
                f"- {task['id']} | {task.get('title', '')} | 负责：{task.get('agent_id', '')} | "
                f"状态：{_team_status_label(project, str(task.get('status', '')))} | 最新快照：{snap_text}"
            )
        if rest:
            print(f"  ……另有 {rest} 个任务未显示")
    return 0


# ---------------------------------------------------------------------------
# audit（结构审计；同时供自动验证调用）
# ---------------------------------------------------------------------------


def evaluate_workspace(
    root: Path,
    project: Dict[str, Any],
    state: Dict[str, Any],
    gate: Dict[str, Any],
    bugs: Dict[str, Any],
    *,
    team: Optional[Dict[str, Any]] = None,
    pending_refresh: bool = False,
    verification_pending: bool = False,
    pending_fix_ids: Optional[List[str]] = None,
) -> Dict[str, Any]:
    errors: List[Dict[str, str]] = []
    warnings: List[Dict[str, str]] = []

    def err(code: str, message: str) -> None:
        errors.append({"code": code, "message": message})

    def warn(code: str, message: str) -> None:
        warnings.append({"code": code, "message": message})

    ui = project_ui(project)
    if team is None:
        try:
            team = load_team(root, project)
        except Exception as exc:  # noqa: BLE001
            err("E_TEAM_INVALID", f"{TEAM_FILE} 格式异常：{exc}")
            team = default_team()
    sysdir = str(project.get("system_dir", ""))
    syspath = root / sysdir
    stats: Dict[str, Any] = {
        "name": project.get("name", "?"),
        "kind_label": project.get("kind_label", project.get("kind", "?")),
        "kind": project.get("kind", "?"),
        "lang": project.get("lang"),
        "revision": state.get("revision"),
        "quality_mode": project.get("quality_mode"),
        "autonomy": project.get("autonomy"),
        "changes": len(state.get("changes") or []),
    }

    # 1. 快照/工具清单渲染一致性与留痕（state.md 待刷新时跳过；tools.md 刷新逻辑不会重写，始终检查）
    if not pending_refresh:
        try:
            expected_state_md = render_state_md(root, project, state, gate, bugs, team)
            state_md_path = syspath / STATE_MD
            if state_md_path.is_file() and read_text(state_md_path).rstrip("\n") != expected_state_md.rstrip("\n"):
                err("E_STATE_MD_MISMATCH", f"{sysdir}/{STATE_MD} 与 {STATE_FILE} 渲染结果不一致（或文件索引已变化），请运行 workspace.py change / verify / snapshot 刷新快照")
        except Exception as exc:  # noqa: BLE001
            err("E_STATE_SCHEMA", f"快照字段异常：{exc}")
    try:
        expected_tools_md = render_tools_md(project, state)
        tools_md_path = syspath / TOOLS_FILE
        if tools_md_path.is_file() and read_text(tools_md_path).rstrip("\n") != expected_tools_md.rstrip("\n"):
            err("E_TOOLS_MD_MISMATCH", f"{sysdir}/{TOOLS_FILE} 与 {STATE_FILE} 不一致，请用 workspace.py tool 重新登记工具")
    except Exception as exc:  # noqa: BLE001
        err("E_STATE_SCHEMA", f"工具清单字段异常：{exc}")

    # 2. 文件夹完整性
    domains = project.get("domains") or []
    top_names: set = set()
    if not domains:
        err("E_DOMAIN_SCHEMA", f"{sysdir}/{PROJECT_FILE} 未登记任何内容文件夹")
    for domain in domains:
        rel = str(domain.get("path", "")).strip() if isinstance(domain, dict) else ""
        parts = Path(rel).parts if rel else ()
        if (
            not rel
            or "/" in rel
            or "\\" in rel
            or rel.startswith(".")
            or rel == sysdir
            or ".." in parts
            or Path(rel).is_absolute()
        ):
            err("E_DOMAIN_INVALID", f"文件夹登记非法：{rel or '（空）'}")
            continue
        if rel in top_names:
            err("E_DOMAIN_INVALID", f"文件夹重复登记：{rel}")
            continue
        top_names.add(rel)
        if not (root / rel).is_dir():
            err("E_MISSING_DOMAIN", f"已登记的文件夹不存在：{rel}/")
    stats["domains"] = len(top_names)

    # 3. 规则清单 AUTO 区块（警告）
    rules_path = syspath / RULES_FILE
    if rules_path.is_file():
        rules_text = read_text(rules_path)
        auth_actual = _extract_marker_block(rules_text, AUTH_START, AUTH_END)
        domains_actual = _extract_marker_block(rules_text, DOMAINS_START, DOMAINS_END)
        if auth_actual != render_auth_block(project) or domains_actual != render_rules_domains_block(project):
            warn(
                "W_RULES_SYNC",
                f"{sysdir}/{RULES_FILE} 的 AUTO 授权或文件夹区块与 {PROJECT_FILE} 不一致（或缺标记）；请同步规则清单",
            )

    # 4. 快照新鲜度与最近自动验证
    try:
        state_ts = parse_iso(state.get("updated_at", "")).timestamp()
    except Exception:  # noqa: BLE001
        state_ts = None
        err("E_STATE_SCHEMA", f"{STATE_FILE} 的 updated_at 不是合法 ISO 时间")
    if state_ts is not None and not pending_refresh:
        latest_mtime, latest_path = latest_watch_change(root, project)
        if latest_path and latest_mtime > state_ts + FRESHNESS_TOLERANCE_SECONDS:
            err(
                "E_SNAPSHOT_STALE",
                f"快照过期：{latest_path} 在快照更新之后被修改，请运行 workspace.py change 或 verify 刷新快照",
            )

    content_files = collect_content_files(root, project)
    stats["files"] = len(content_files)
    verify_files = [{"path": item["path"], "mtime": item["mtime"]} for item in content_files]
    for entry in _iter_allowed_root_files(root, project):
        try:
            verify_files.append({"path": entry.name, "mtime": entry.stat().st_mtime})
        except OSError:
            continue
    standard_completed = (
        project.get("quality_mode") == "standard" and state.get("status") == "completed"
    )
    if verify_files and not pending_refresh and not verification_pending:
        lv = state.get("last_verification")
        lv_ts: Optional[float] = None
        if isinstance(lv, dict) and lv.get("at"):
            try:
                lv_ts = parse_iso(str(lv.get("at"))).timestamp()
            except Exception:  # noqa: BLE001
                lv_ts = None
        latest_file = max(verify_files, key=lambda item: item["mtime"])
        if lv_ts is None:
            warn(
                "W_VERIFICATION_STALE",
                f"内容文件尚未经过自动验证（最近修改：{latest_file['path']}）；请运行 workspace.py change 或 verify",
            )
            if standard_completed:
                err(
                    "E_VERIFICATION_STALE_ON_COMPLETE",
                    "标准模式下状态为已完成，但内容文件尚未经过自动验证；请运行 workspace.py verify 或 change",
                )
        elif latest_file["mtime"] > lv_ts + FRESHNESS_TOLERANCE_SECONDS:
            warn(
                "W_VERIFICATION_STALE",
                f"内容文件在上次自动验证之后被修改（{latest_file['path']}）；请运行 workspace.py change 或 verify",
            )
            if standard_completed:
                err(
                    "E_VERIFICATION_STALE_ON_COMPLETE",
                    f"标准模式下状态为已完成，但 {latest_file['path']} 在上次自动验证之后被修改；请运行 workspace.py verify 或 change",
                )
    if not pending_refresh and not verification_pending:
        lv_now = state.get("last_verification")
        if isinstance(lv_now, dict) and lv_now.get("status") == "failed":
            warn("W_VERIFICATION_FAILED", "最近一次自动验证未通过；修正问题后请运行 workspace.py verify 或 change 重新验证")
            if standard_completed:
                err(
                    "E_VERIFICATION_FAILED_ON_COMPLETE",
                    "标准模式下状态为已完成，但最近一次自动验证未通过；请修正并重新运行 workspace.py verify",
                )

    # 5. 变更留痕与快照一致
    if not pending_refresh:
        changelog_path = syspath / CHANGELOG_FILE
        if changelog_path.is_file():
            lines = [line for line in read_text(changelog_path).split("\n") if line.strip()]
            if not lines:
                err("E_TRACE_EMPTY", f"{sysdir}/{CHANGELOG_FILE} 为空，缺少留痕记录")
            else:
                try:
                    last_record = json.loads(lines[-1])
                    if not isinstance(last_record, dict):
                        raise ValueError("记录不是对象")
                except Exception:  # noqa: BLE001
                    err("E_TRACE_BAD", f"{sysdir}/{CHANGELOG_FILE} 最后一行不是合法 JSON 记录")
                else:
                    if last_record.get("revision") != state.get("revision") or last_record.get("at") != state.get("updated_at"):
                        err(
                            "E_TRACE_MISMATCH",
                            f"变更记录与快照不一致（记录 revision={last_record.get('revision')}，快照 revision={state.get('revision')}）；请通过 workspace.py 命令更新状态，勿手工改快照",
                        )

    # 6. 工具扫描
    scan = state.get("tool_scan") or {}
    if not scan.get("scanned_at") or not scan.get("tools"):
        err("E_TOOL_SCAN_MISSING", "尚未登记工具扫描结果：创作前必须先扫描可用工具并运行 workspace.py tool ... 登记")

    # 7. 产物登记路径有效
    for item in state.get("artifacts") or []:
        rel = str(item.get("path", "")).strip() if isinstance(item, dict) else ""
        parts = Path(rel).parts if rel else ()
        if (
            not rel
            or Path(rel).is_absolute()
            or ".." in parts
            or not parts
            or parts[0] == sysdir
            or not root.joinpath(*parts).exists()
        ):
            err(
                "E_ARTIFACT_MISSING",
                f"产物登记中的路径已不存在或非法：{rel or '（空）'}；请用 snapshot --forget-artifact 移除旧登记或重新登记新路径",
            )

    # 8. 目标与状态一致性
    if not str(project.get("objective", "")).strip():
        warn("W_OBJECTIVE_MISSING", "尚未明确创作目标与验收范围，请用 workspace.py snapshot --objective \"...\" 补充")
    if state.get("status") == "completed" and (state.get("in_progress") or state.get("blocked")):
        warn("W_STATUS_INCONSISTENT", "快照状态为「已完成」，但进行中或阻塞列表仍有内容，请核对快照")

    # 9. Bug 清单
    all_bugs = bugs.get("bugs") or []
    seen_bug_ids: set = set()
    open_bugs: List[Dict[str, Any]] = []
    fixed_bugs: List[Dict[str, Any]] = []
    for bug in all_bugs:
        if not isinstance(bug, dict):
            err("E_BUG_INVALID", "Bug 记录格式异常")
            continue
        bid = str(bug.get("id", ""))
        status = bug.get("status")
        if not bid or bid in seen_bug_ids:
            err("E_BUG_INVALID", f"Bug 编号为空或重复：{bid or '（空）'}")
            continue
        seen_bug_ids.add(bid)
        if status not in ("open", "fixed"):
            err("E_BUG_INVALID", f"Bug {bid} 状态非法：{status}")
            continue
        if status == "open":
            open_bugs.append(bug)
            continue
        fix = bug.get("fix")
        if not isinstance(fix, dict) or not fix.get("fixed_at") or not one_line(fix.get("summary", "")):
            err("E_BUG_FIX_UNVERIFIED", f"Bug {bid} 标记为已修复，但缺少修复时间、修复内容或自动验证记录")
            continue
        if fix.get("verify_status") != "passed":
            err("E_BUG_FIX_UNVERIFIED", f"Bug {bid} 标记为已修复，但修复未通过自动验证")
        try:
            seen_ts = parse_iso(str(bug.get("first_seen", ""))).timestamp()
            fixed_ts = parse_iso(str(fix.get("fixed_at", ""))).timestamp()
            if fixed_ts + 1 < seen_ts:
                err("E_BUG_INVALID", f"Bug {bid} 的修复时间早于首次出现时间")
        except Exception:  # noqa: BLE001
            err("E_BUG_INVALID", f"Bug {bid} 的首次出现或修复时间不是合法 ISO 时间")
        fixed_bugs.append(bug)
    stats["bugs"] = len(all_bugs)
    stats["open_bugs"] = len(open_bugs)
    stats["fixed_bugs"] = len(fixed_bugs)
    pending_fix_set = set(pending_fix_ids or [])
    open_for_warning = [b for b in open_bugs if str(b.get("id")) not in pending_fix_set] if verification_pending else open_bugs
    if open_for_warning:
        warn(
            "W_OPEN_BUGS",
            f"仍有 {len(open_for_warning)} 个未修复 Bug：" + "、".join(str(b.get("id")) for b in open_for_warning),
        )
        if project.get("quality_mode") == "standard" and state.get("status") == "completed":
            err(
                "E_OPEN_BUGS_ON_COMPLETE",
                f"标准模式下状态为已完成，但仍有 {len(open_for_warning)} 个未修复 Bug；请先修复并通过自动验证",
            )

    # 10. 半成品/占位标记
    quality_mode = project.get("quality_mode", "standard")
    hits = scan_placeholders(root, project)
    if hits:
        code = "E_PLACEHOLDER" if quality_mode == "standard" else "W_PLACEHOLDER"
        target = errors if quality_mode == "standard" else warnings
        for hit in hits[:15]:
            tail = "；标准模式不允许交付半成品或占位内容" if quality_mode == "standard" else "；随意模式可保留草稿，但不得作为成品交付"
            target.append(
                {"code": code, "message": f"检测到未完成或占位标记「{hit['token']}」（{hit['path']}:{hit['line']}）{tail}"}
            )
        if len(hits) > 15:
            target.append({"code": code, "message": f"另有 {len(hits) - 15} 处占位标记未逐条列出，请清理后重新审计"})

    # 11. 顶层文件夹与根目录散落文件（警告）
    allowed_root = project.get("root_files_allowed") or {}
    ignored_top = {"__pycache__", "node_modules"}
    try:
        root_entries = sorted(root.iterdir(), key=lambda item: item.name)
    except OSError as exc:
        err("E_ROOT_IO", f"无法读取项目根目录：{exc}")
        root_entries = []
    for entry in root_entries:
        name = entry.name
        if name.startswith(".") or name == sysdir or name in ignored_top:
            continue
        if entry.is_dir():
            if name not in top_names:
                warn("W_UNREGISTERED_DIR", f"顶层文件夹未登记：{name}/；请运行 workspace.py domain add 登记，或归位到已有文件夹")
        elif entry.is_file():
            allowed = any(name == pattern or fnmatch.fnmatchcase(name, pattern) for pattern in allowed_root)
            if not allowed:
                warn("W_STRAY_ROOT_FILE", f"根目录存在未登记文件：{name}；请归位到所属文件夹，或用 workspace.py allow-root 登记")

    # 12. 素材样张闸门
    families = gate.get("families") or {}
    stats["gate_families"] = len(families)
    for family_name, family in families.items():
        if not isinstance(family, dict):
            err("E_GATE_STATUS", f"素材族「{family_name}」记录格式异常")
            continue
        status = family.get("status")
        if status not in GATE_LABEL_KEYS:
            err("E_GATE_STATUS", f"素材族「{family_name}」状态未知：{status}")
            continue
        sample_path = family.get("sample_path")
        if sample_path:
            parts = Path(str(sample_path)).parts
            target = root.joinpath(*parts)
            if Path(str(sample_path)).is_absolute() or ".." in parts or not target.is_file():
                err("E_GATE_SAMPLE_MISSING", f"素材族「{family_name}」登记的样张不存在：{sample_path}")
        if status in ("batch_authorized", "batch_completed"):
            if not sample_path:
                err("E_GATE_SAMPLE_MISSING", f"素材族「{family_name}」已进入批量阶段但未登记样张")
            review = family.get("last_review") or {}
            if review.get("result") != "pass":
                err("E_GATE_REVIEW_MISSING", f"素材族「{family_name}」已进入批量阶段但缺少自检通过记录")
            approval = family.get("approval") or {}
            if not approval or not str(approval.get("evidence", "")).strip():
                err("E_GATE_APPROVAL_MISSING", f"素材族「{family_name}」已进入批量阶段但缺少批准记录或批准依据")
            else:
                if approval.get("via") not in ("user", "self"):
                    err("E_GATE_APPROVAL_INVALID", f"素材族「{family_name}」批准方式非法：{approval.get('via')}")
                if approval.get("via") == "self" and approval.get("autonomy_at_approval") != "self_direct":
                    err("E_GATE_SELF_APPROVAL", f"素材族「{family_name}」在未获自主授权时以自主方式批准样张")
            if status == "batch_completed":
                batch = family.get("batch") or {}
                if not isinstance(batch.get("count"), int) or batch.get("count", 0) < 1 or not str(batch.get("checked", "")).strip():
                    err("E_GATE_BATCH_INCOMPLETE", f"素材族「{family_name}」批量完成记录不完整（需记录数量与抽检结论）")
        if status not in ("batch_completed", "abandoned"):
            warn(
                "W_GATE_OPEN",
                f"素材族「{family_name}」样张闸门尚未完成（当前：{ui['gate'].get(status, status)}）；交付前应完成或明确放弃",
            )

    # 13. 团队智能体、任务快照与 Bug 派发
    team_agents = [a for a in team.get("agents") or [] if isinstance(a, dict)]
    team_tasks = [t for t in team.get("tasks") or [] if isinstance(t, dict)]
    team_routes = [r for r in team.get("bug_routes") or [] if isinstance(r, dict)]
    stats["team_agents"] = len(team_agents)
    stats["team_tasks"] = len(team_tasks)
    if (team_agents or team_tasks or team_routes) and (
        team.get("requirements_complete") is not True or team.get("budget_confirmed") is not True
    ):
        err(
            "E_TEAM_UNCONFIRMED",
            "已登记团队智能体/任务/Bug 派发，但需求完整性或资产/Token 预算尚未确认；"
            "调用团队前必须先向用户确认并用 workspace.py team config 登记",
        )
    agent_scopes_map: Dict[str, List[str]] = {}
    all_scopes: List[Tuple[str, str]] = []
    for agent in team_agents:
        aid = one_line(agent.get("id", ""))
        if not aid or aid in agent_scopes_map:
            err("E_TEAM_INVALID", f"智能体编号为空或重复：{aid or '（空）'}")
            continue
        if not one_line(agent.get("role", "")):
            err("E_TEAM_INVALID", f"智能体 {aid} 缺少角色")
        raw_scopes = agent.get("scopes") if isinstance(agent.get("scopes"), list) else []
        if not raw_scopes:
            err("E_TEAM_INVALID", f"智能体 {aid} 缺少专属范围")
        norm_scopes: List[str] = []
        for raw_scope in raw_scopes:
            try:
                rel, _ = normalize_rel(root, project, str(raw_scope), must_exist=False, label="智能体专属范围")
            except WorkspaceError as exc:
                err("E_TEAM_SCOPE_VIOLATION", f"智能体 {aid} 范围非法：{exc}")
                continue
            for other_id, other_scope in all_scopes:
                if other_id != aid and _team_scopes_conflict(rel, other_scope):
                    err(
                        "E_TEAM_SCOPE_VIOLATION",
                        f"智能体 {aid} 的范围「{rel}」与 {other_id} 的范围「{other_scope}」重叠或嵌套（禁止越权）",
                    )
            norm_scopes.append(rel)
            all_scopes.append((aid, rel))
            if not root.joinpath(*Path(rel).parts).exists():
                warn("W_TEAM_SCOPE_MISSING", f"智能体 {aid} 的专属范围路径尚不存在：{rel}")
        agent_scopes_map[aid] = norm_scopes
    task_map: Dict[str, Dict[str, Any]] = {}
    for task in team_tasks:
        tid = one_line(task.get("id", ""))
        if not tid or tid in task_map:
            err("E_TEAM_INVALID", f"任务编号为空或重复：{tid or '（空）'}")
            continue
        task_map[tid] = task
        owner = one_line(task.get("agent_id", ""))
        owner_scopes: List[str] = []
        if owner not in agent_scopes_map:
            err("E_TEAM_INVALID", f"任务 {tid} 归属的智能体不存在：{owner or '（空）'}")
        else:
            owner_scopes = agent_scopes_map[owner]
        if task.get("status") not in TEAM_TASK_STATUSES:
            err("E_TEAM_INVALID", f"任务 {tid} 状态非法：{task.get('status')}")
        for raw_scope in task.get("scope") if isinstance(task.get("scope"), list) else []:
            try:
                rel, _ = normalize_rel(root, project, str(raw_scope), must_exist=False, label="任务范围")
            except WorkspaceError as exc:
                err("E_TEAM_SCOPE_VIOLATION", f"任务 {tid} 范围非法：{exc}")
                continue
            if owner in agent_scopes_map and not any(_path_within(rel, s) for s in owner_scopes):
                err(
                    "E_TEAM_SCOPE_VIOLATION",
                    f"任务 {tid} 的范围「{rel}」超出负责智能体 {owner} 的专属范围（禁止越权）",
                )
        snaps = task.get("snapshots") if isinstance(task.get("snapshots"), list) else []
        for snap in snaps:
            if not isinstance(snap, dict) or not snap.get("at") or not one_line(snap.get("summary", "")):
                err("E_TEAM_INVALID", f"任务 {tid} 存在不完整的状态快照")
                continue
            if one_line(snap.get("agent_id", "")) != owner:
                err(
                    "E_TEAM_SCOPE_VIOLATION",
                    f"任务 {tid} 的状态快照由非负责智能体写入：{snap.get('agent_id') or '（空）'}",
                )
            for raw_file in snap.get("files") or []:
                try:
                    rel, _ = normalize_rel(root, project, str(raw_file), must_exist=False, label="快照文件")
                except WorkspaceError as exc:
                    err("E_TEAM_SCOPE_VIOLATION", f"任务 {tid} 快照文件非法：{exc}")
                    continue
                if owner in agent_scopes_map and not any(_path_within(rel, s) for s in owner_scopes):
                    err(
                        "E_TEAM_SCOPE_VIOLATION",
                        f"任务 {tid} 快照登记的文件「{rel}」超出 {owner} 的专属范围（禁止越权）",
                    )
        if not snaps and task.get("status") == "done":
            warn("W_TEAM_SNAPSHOT_MISSING", f"任务 {tid} 已标记完成但没有任何智能体状态快照")
    seen_routed_bugs: set = set()
    bug_by_id = {one_line(b.get("id", "")): b for b in all_bugs if isinstance(b, dict)}
    for route in team_routes:
        bug_id = one_line(route.get("bug_id", ""))
        agent_id = one_line(route.get("agent_id", ""))
        task_id = one_line(route.get("task_id", ""))
        seen_routed_bugs.add(bug_id)
        if bug_id not in seen_bug_ids:
            err("E_TEAM_BUG_ROUTE", f"Bug 派发记录引用了不存在的 Bug：{bug_id or '（空）'}")
        if agent_id not in agent_scopes_map:
            err("E_TEAM_BUG_ROUTE", f"Bug {bug_id} 派发的智能体不存在：{agent_id or '（空）'}")
        if bug_id in bug_by_id and agent_id in agent_scopes_map:
            routed_bug = bug_by_id[bug_id]
            loc_targets = [str(f) for f in routed_bug.get("files") or []] + [
                str(f).strip("/") for f in routed_bug.get("folders") or []
            ]
            for raw_loc in loc_targets:
                try:
                    rel_loc, _ = normalize_rel(root, project, raw_loc, must_exist=False, label="Bug 位置")
                except WorkspaceError as exc:
                    err("E_TEAM_BUG_ROUTE", f"Bug {bug_id} 派发记录的位置非法：{exc}")
                    continue
                if not any(_path_within(rel_loc, s) for s in agent_scopes_map[agent_id]):
                    err(
                        "E_TEAM_SCOPE_VIOLATION",
                        f"Bug {bug_id} 派发给 {agent_id}，但位置「{rel_loc}」不在其专属范围（禁止越权）",
                    )
        if task_id:
            if task_id not in task_map:
                err("E_TEAM_BUG_ROUTE", f"Bug {bug_id} 派发关联的任务不存在：{task_id}")
            elif one_line(task_map[task_id].get("agent_id", "")) != agent_id:
                err(
                    "E_TEAM_SCOPE_VIOLATION",
                    f"Bug {bug_id} 派发给 {agent_id}，但关联任务 {task_id} 归属 "
                    f"{task_map[task_id].get('agent_id')}（禁止越权）",
                )

    return {"ok": not errors, "errors": errors, "warnings": warnings, "stats": stats}


def _finish_audit(
    root: Path,
    errors: List[Dict[str, str]],
    warnings: List[Dict[str, str]],
    stats: Dict[str, Any],
    args: argparse.Namespace,
) -> int:
    strict_fail = bool(args.strict and warnings)
    ok = not errors and not (args.strict and warnings)
    result = {
        "ok": ok,
        "root": str(root),
        "strict": bool(args.strict),
        "errors": errors,
        "warnings": warnings,
        "stats": stats,
    }
    if args.json_output:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"审计：{stats.get('name', '?')}（{stats.get('kind_label', '?')}）")
        for item in errors:
            print(f"[错误] {item['code']}: {item['message']}")
        for item in warnings:
            print(f"[警告] {item['code']}: {item['message']}")
        suffix = "；严格模式下警告也计为失败" if strict_fail else ""
        print(f"结果：{'PASS' if ok else 'FAIL'}（{len(errors)} 个错误，{len(warnings)} 个警告{suffix}）")
    return 0 if ok else 1


def cmd_audit(args: argparse.Namespace) -> int:
    root = resolve_root(args.root)
    errors: List[Dict[str, str]] = []
    warnings: List[Dict[str, str]] = []
    stats: Dict[str, Any] = {"name": "?", "kind_label": "?"}
    sysdir = discover_system_dir(root)
    if not sysdir:
        errors.append(
            {"code": "E_MISSING_FILE", "message": "未找到系统管理文件夹（project.json），请确认项目根目录，或先运行 init 初始化工作区"}
        )
        return _finish_audit(root, errors, warnings, stats, args)
    syspath = root / sysdir
    required = list(REQUIRED_MANAGEMENT_FILES)
    for filename in required:
        if not (syspath / filename).is_file():
            errors.append({"code": "E_MISSING_FILE", "message": f"缺少管理文件：{sysdir}/{filename}"})

    def safe_load(path: Path) -> Optional[Dict[str, Any]]:
        try:
            data = read_json(path)
            if not isinstance(data, dict):
                raise WorkspaceError(f"{sysdir}/{path.name} 顶层应为对象")
            return data
        except WorkspaceError as exc:
            errors.append({"code": "E_BAD_JSON", "message": str(exc)})
            return None

    project = state = bugs = team = None
    gate: Dict[str, Any] = default_gate()
    if (syspath / PROJECT_FILE).is_file():
        project = safe_load(syspath / PROJECT_FILE)
    if (syspath / STATE_FILE).is_file():
        state = safe_load(syspath / STATE_FILE)
    if (syspath / BUGS_FILE).is_file():
        bugs = safe_load(syspath / BUGS_FILE)
    if (syspath / TEAM_FILE).is_file():
        team = safe_load(syspath / TEAM_FILE)
    if (syspath / GATE_FILE).is_file():
        loaded_gate = safe_load(syspath / GATE_FILE)
        if loaded_gate is not None:
            loaded_gate.setdefault("families", {})
            gate = loaded_gate
    if project is None or state is None or bugs is None:
        return _finish_audit(root, errors, warnings, stats, args)
    if not isinstance(bugs.get("bugs"), list):
        errors.append({"code": "E_BAD_JSON", "message": f"{sysdir}/{BUGS_FILE} 缺少 bugs 数组"})
        return _finish_audit(root, errors, warnings, stats, args)
    try:
        result = evaluate_workspace(
            root,
            project,
            state,
            gate,
            bugs,
            team=team if team is not None else default_team(),
            pending_refresh=False,
            verification_pending=False,
        )
    except Exception as exc:  # noqa: BLE001
        errors.append({"code": "E_STATE_SCHEMA", "message": f"工作区结构异常：{exc}"})
        return _finish_audit(root, errors, warnings, stats, args)
    errors.extend(result["errors"])
    warnings.extend(result["warnings"])
    return _finish_audit(root, errors, warnings, result["stats"], args)


# ---------------------------------------------------------------------------
# argparse
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="workspace.py",
        description="系统化规则：多语言/需求定制文件夹的创作工作区管理工具（init/snapshot/change/verify/checks/bug/domain/mode/tool/allow-root/gate/team/cleanup/locate/audit）。",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="初始化创作工作区（按用户首次发言语言锁定语言，按需求定制文件夹）")
    p.add_argument("root", help="项目根目录")
    p.add_argument("--name", required=True, help="项目或作品名称")
    p.add_argument("--kind", default=None, help="作品类型：不使用 --plan 时仅支持 novel（小说）/ game（游戏）/ general（通用创作）；使用 --plan 时可省略或用任意自定义名称")
    p.add_argument("--plan", default=None, help="需求定制的文件夹规划 JSON（label/domains/optional/rules/pending；不限创作类型，如建模、作文、数学计算、教育视频、各类玩法游戏）")
    p.add_argument("--lang", default=None, help="语言代码（必填；zh/en 或中文/English 等别名；新项目=用户首次发言语言并锁定，后续语言变化不改名；--adopt 接管已有内容时=当前工作文件夹已有内容的语言，新建沿用且不改已有文件夹名）；其他语言配合 --lang-pack")
    p.add_argument("--lang-pack", dest="lang_pack", default=None, help="其他语言的自定义语言包 JSON 文件（参考 assets/locales/zh.json 或 en.json 生成；结构见 references/language-packs.md）")
    p.add_argument("--objective", default="", help="创作目标与验收范围")
    p.add_argument("--mode", choices=["standard", "casual"], default="standard", help="质量模式：standard=以更好的结果为导向（默认，严谨认真、尽可能完整准确可用），casual=用户明确授权可随意")
    p.add_argument("--autonomy", choices=["confirm", "self_direct"], default="confirm", help="自主程度：confirm=需确认（默认），self_direct=用户授权自行发挥/自行决定")
    p.add_argument("--authorization", default="", help="授权依据（用户原话）；切换为随意或自主模式时必填")
    p.add_argument("--adopt", action="store_true", help="接管/继续非空目录中的已有内容（文件夹内创作及接管/继续已有工作文件夹同样必须写状态快照；先查看现有内容；不覆盖、不重命名已有文件与文件夹，新建沿用当前文件夹语言，登记已有文件夹和根文件）")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("snapshot", help="更新状态快照并追加变更留痕（计划/清单/产物登记；文件改动请用 change）")
    p.add_argument("root", help="项目根目录")
    p.add_argument("--phase", help="当前阶段")
    p.add_argument("--status", choices=["in_progress", "blocked", "completed"], help="整体状态")
    p.add_argument("--summary", help="当前摘要（一句话说明现状）")
    p.add_argument("--objective", help="创作目标与验收范围（写入 project.json）")
    p.add_argument("--done", action="append", metavar="条目", help="已完成列表（传入即整体替换，可重复传参）")
    p.add_argument("--doing", action="append", metavar="条目", help="进行中列表（传入即整体替换，可重复传参）")
    p.add_argument("--pending", action="append", metavar="条目", help="待办列表（传入即整体替换，可重复传参）")
    p.add_argument("--blocked", action="append", metavar="条目", help="阻塞列表（传入即整体替换，可重复传参）")
    p.add_argument("--next", action="append", metavar="条目", help="下一步列表（传入即整体替换，可重复传参）")
    p.add_argument("--question", action="append", metavar="条目", help="待确认问题列表（传入即整体替换，可重复传参）")
    p.add_argument("--decision", action="append", metavar="条目", help="追加关键决策（只增不删，重复项自动忽略）")
    p.add_argument("--clear", action="append", metavar="类别", help="清空列表：done,doing,pending,blocked,next,question（可逗号分隔）")
    p.add_argument("--artifact", action="append", metavar="路径[#状态]", help="登记或更新产物（如 正文/第001章.md#定稿；可重复传参）")
    p.add_argument("--forget-artifact", dest="forget_artifact", action="append", metavar="路径", help="从产物登记移除已废弃路径")
    p.add_argument("--note", help="本次推进的留痕说明")
    p.set_defaults(func=cmd_snapshot)

    p = sub.add_parser("change", help="记录一次文件改动：按时间/文件夹/文件留痕并自动验证")
    p.add_argument("root", help="项目根目录")
    p.add_argument("--summary", required=True, help="改动内容摘要（改了什么）")
    p.add_argument("--folder", action="append", metavar="文件夹", help="所在文件夹（可重复；未传时从 --file 自动推导）")
    p.add_argument("--file", action="append", metavar="文件", help="改动的文件（已存在、项目内，可重复）")
    p.add_argument("--bug-fix", dest="bug_fix", action="append", metavar="BUG编号", help="本次改动修复的 Bug 编号（可重复；自动验证通过后才登记为已修复）")
    p.add_argument("--artifact", action="append", metavar="路径[#状态]", help="同时登记/更新产物（可重复）")
    p.add_argument("--note", default="", help="补充说明")
    p.set_defaults(func=cmd_change)

    p = sub.add_parser("verify", help="立即运行自动验证（结构审计 + 项目检查命令）并更新快照")
    p.add_argument("root", help="项目根目录")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("checks", help="管理自动验证命令（change / bug fix / verify 会自动执行）")
    csub = p.add_subparsers(dest="checks_command", required=True)
    ca = csub.add_parser("add", help="登记或更新自动验证命令")
    ca.add_argument("root", help="项目根目录")
    ca.add_argument("--name", required=True, help="检查名称（唯一），如 单元测试、构建校验")
    ca.add_argument("--command", required=True, help="在项目根目录执行的验证命令")
    ca.add_argument("--timeout", type=int, default=120, help="超时秒数（1–3600，默认 120）")
    ca.set_defaults(func=cmd_checks_add)
    cr = csub.add_parser("remove", help="移除自动验证命令")
    cr.add_argument("root", help="项目根目录")
    cr.add_argument("--name", required=True, help="检查名称")
    cr.set_defaults(func=cmd_checks_remove)
    cl = csub.add_parser("list", help="列出自动验证命令")
    cl.add_argument("root", help="项目根目录")
    cl.set_defaults(func=cmd_checks_list)

    p = sub.add_parser("bug", help="Bug 清单：登记未修复 Bug、修复（自动验证通过才标记已修复）、重新打开")
    bsub = p.add_subparsers(dest="bug_command", required=True)
    ba = bsub.add_parser("add", help="登记一个未修复 Bug（记录首次出现时间与位置）")
    ba.add_argument("root", help="项目根目录")
    ba.add_argument("--title", required=True, help="Bug 问题简述")
    ba.add_argument("--detail", default="", help="详细描述/复现现象")
    ba.add_argument("--severity", default="", help="严重程度（可选，如 高/中/低）")
    ba.add_argument("--file", action="append", metavar="文件", help="问题所在文件（可重复；与 --folder 至少填一项）")
    ba.add_argument("--folder", action="append", metavar="文件夹", help="问题所在文件夹（可重复）")
    ba.add_argument("--found-at", dest="found_at", default="", help="Bug 实际首次出现时间：YYYY-MM-DD HH:MM 或 ISO（默认当前时间）")
    ba.add_argument("--found-note", dest="found_note", default="", help="首次出现场景说明（可选）")
    ba.add_argument("--note", default="", help="登记备注")
    ba.set_defaults(func=cmd_bug_add)
    bf = bsub.add_parser("fix", help="修复 Bug：记录改动并自动验证，通过后才登记修复时间")
    bf.add_argument("root", help="项目根目录")
    bf.add_argument("bug_id", help="Bug 编号，如 BUG-001")
    bf.add_argument("--fix", required=True, help="修复内容说明（修复了什么）")
    bf.add_argument("--file", action="append", metavar="文件", help="修复涉及的文件（默认沿用 Bug 登记位置）")
    bf.add_argument("--folder", action="append", metavar="文件夹", help="修复涉及的文件夹（默认沿用 Bug 登记位置）")
    bf.add_argument("--note", default="", help="补充说明")
    bf.set_defaults(func=cmd_bug_fix)
    br = bsub.add_parser("reopen", help="重新打开已修复的 Bug（保留历史记录）")
    br.add_argument("root", help="项目根目录")
    br.add_argument("bug_id", help="Bug 编号")
    br.add_argument("--reason", required=True, help="重新打开原因")
    br.set_defaults(func=cmd_bug_reopen)

    p = sub.add_parser("domain", help="文件夹归属管理")
    dsub = p.add_subparsers(dest="domain_command", required=True)
    da = dsub.add_parser("add", help="登记并创建新的顶层内容文件夹")
    da.add_argument("root", help="项目根目录")
    da.add_argument("path", help="新的顶层文件夹名（单层，项目语言命名）")
    da.add_argument("--purpose", required=True, help="该文件夹放什么")
    da.add_argument("--not-for", dest="not_for", default="", help="该文件夹不放什么（边界）")
    da.add_argument("--label", default="", help="显示名称（默认同文件夹名）")
    da.add_argument("--note", default="", help="变更说明")
    da.set_defaults(func=cmd_domain_add)
    du = dsub.add_parser("update", help="更新已登记文件夹的用途、边界或显示名")
    du.add_argument("root", help="项目根目录")
    du.add_argument("path", help="已登记的顶层文件夹名")
    du.add_argument("--purpose", default=None, help="新用途")
    du.add_argument("--not-for", dest="not_for", default=None, help="新边界（不放什么）")
    du.add_argument("--label", default=None, help="新显示名")
    du.add_argument("--note", default="", help="变更说明")
    du.set_defaults(func=cmd_domain_update)

    p = sub.add_parser("mode", help="更新质量模式/自主程度并记录授权依据")
    p.add_argument("root", help="项目根目录")
    p.add_argument("--mode", choices=["standard", "casual"], help="质量模式")
    p.add_argument("--autonomy", choices=["confirm", "self_direct"], help="自主程度")
    p.add_argument("--evidence", required=True, help="用户原话或明确授权依据")
    p.set_defaults(func=cmd_mode)

    p = sub.add_parser("tool", help="登记工具扫描结果并更新工具清单")
    p.add_argument("root", help="项目根目录")
    p.add_argument("--add", action="append", metavar="名称|类别|状态|用途|备注", help='登记一项工具；可重复')
    p.add_argument("--replace-all", action="store_true", help="清空旧清单后写入本次扫描结果（全新扫描时使用）")
    p.add_argument("--note", default="", help="扫描说明")
    p.set_defaults(func=cmd_tool)

    p = sub.add_parser("allow-root", help="登记允许放在根目录的文件名或通配模式")
    p.add_argument("root", help="项目根目录")
    p.add_argument("pattern", help="文件名或通配模式，如 package.json、*.bat")
    p.add_argument("--reason", required=True, help="允许原因/用途")
    p.set_defaults(func=cmd_allow_root)

    p = sub.add_parser("gate", help="素材样张闸门（使用 AIGC 前须先获用户明确同意；先一张样张、自检、确认查看/批准、再批量）")
    gsub = p.add_subparsers(dest="gate_command", required=True)
    gs = gsub.add_parser("sample", help="登记已生成的 1 张样张（须已获用户同意使用 AIGC）")
    gs.add_argument("root", help="项目根目录")
    gs.add_argument("--family", required=True, help="素材族名称，如 角色立绘、封面、UI 图标")
    gs.add_argument("--path", required=True, help="样张文件路径（项目内已存在）")
    gs.add_argument("--tool", default="", help="实际使用的生成工具/模型")
    gs.add_argument("--prompt", default="", help="提示词或生成参数（可留空）")
    gs.add_argument("--notes", default="", help="样张说明（建议注明已获用户同意使用 AIGC）")
    gs.set_defaults(func=cmd_gate_sample)
    gr = gsub.add_parser("review", help="登记自行查看样本后的自检结论")
    gr.add_argument("root", help="项目根目录")
    gr.add_argument("--family", required=True, help="素材族名称")
    gr.add_argument("--result", choices=["pass", "fail"], required=True, help="自检结论")
    gr.add_argument("--notes", required=True, help="逐项核对结论或未通过原因")
    gr.set_defaults(func=cmd_gate_review)
    ga = gsub.add_parser("approve", help="批准样张进入批量阶段")
    ga.add_argument("root", help="项目根目录")
    ga.add_argument("--family", required=True, help="素材族名称")
    ga.add_argument("--via", choices=["user", "self"], required=True, help="user=用户明确同意；self=自主模式下自行批准")
    ga.add_argument("--evidence", required=True, help="用户明确同意原话，或自主决定与自查依据")
    ga.set_defaults(func=cmd_gate_approve)
    gb = gsub.add_parser("batch-done", help="登记批量完成与抽检结论")
    gb.add_argument("root", help="项目根目录")
    gb.add_argument("--family", required=True, help="素材族名称")
    gb.add_argument("--count", type=int, required=True, help="批量生成的素材数量")
    gb.add_argument("--checked", required=True, help="抽检结论（核对项与结果）")
    gb.add_argument("--outputs", default="", help="批量产物目录或清单（可选）")
    gb.add_argument("--notes", default="", help="补充说明（可选）")
    gb.set_defaults(func=cmd_gate_batch_done)
    gx = gsub.add_parser("reset", help="重置闸门，须重新出样张")
    gx.add_argument("root", help="项目根目录")
    gx.add_argument("--family", required=True, help="素材族名称")
    gx.add_argument("--reason", required=True, help="重置原因")
    gx.set_defaults(func=cmd_gate_reset)
    gq = gsub.add_parser("abandon", help="明确放弃素材族或方案（不再要求完成批量）")
    gq.add_argument("root", help="项目根目录")
    gq.add_argument("--family", required=True, help="素材族名称")
    gq.add_argument("--reason", required=True, help="放弃原因")
    gq.set_defaults(func=cmd_gate_abandon)
    gc = gsub.add_parser("check", help="检查是否允许批量（仅当已获批时退出码为 0）")
    gc.add_argument("root", help="项目根目录")
    gc.add_argument("--family", required=True, help="素材族名称")
    gc.set_defaults(func=cmd_gate_check)

    p = sub.add_parser("team", help="团队智能体规范：需求/预算确认、智能体专属范围、任务分配、状态快照与 Bug 派发")
    tsub = p.add_subparsers(dest="team_command", required=True)

    tc = tsub.add_parser("config", help="登记团队调用前对用户需求完整性与资产/Token 预算的确认结果（用户说明预算充足或无上限即视为已确认）")
    tc.add_argument("root", help="项目根目录")
    tc.add_argument("--requirements", choices=["yes", "no"], required=True, help="用户需求是否已确认完整")
    tc.add_argument("--budget", choices=["yes", "no"], required=True, help="可调用资产/Token 预算是否已向用户确认（用户说明预算充足/无上限也选 yes，并在 --note 写明）")
    tc.add_argument("--note", default="", help="确认说明（预算范围、用户答复等；预算充足/无上限请注明，允许充分探索、试验、对比、重构与多轮优化）")
    tc.set_defaults(func=cmd_team_config)

    ta = tsub.add_parser("agent", help="管理团队专属智能体（原本负责该项目/模块的智能体）及其写入/产出专属范围（范围互不重叠，不可越权改动）")
    tasub = ta.add_subparsers(dest="team_agent_command", required=True)
    taa = tasub.add_parser("add", help="登记一个专属智能体（原负责智能体）及其专属范围（须先完成 team config 确认）")
    taa.add_argument("root", help="项目根目录")
    taa.add_argument("--id", default=None, help="智能体编号（默认自动 AGENT-001…）")
    taa.add_argument("--name", default="", help="智能体名称（默认同角色）")
    taa.add_argument("--role", required=True, help="专属角色/职责，如 玩法设计、代码编写、角色设定、数值审核")
    taa.add_argument("--scope", action="append", required=True, metavar="路径", help="专属范围（项目内文件夹或文件相对路径，可重复；不可与其他智能体重叠或嵌套）")
    taa.add_argument("--note", default="", help="备注")
    taa.set_defaults(func=cmd_team_agent_add)

    tt = tsub.add_parser("task", help="管理分配给专属智能体（原负责智能体）的任务及其状态")
    ttsub = tt.add_subparsers(dest="team_task_command", required=True)
    tta = ttsub.add_parser("add", help="把任务或返工任务分配给原本负责的专属智能体（任务范围必须在智能体专属范围内）")
    tta.add_argument("root", help="项目根目录")
    tta.add_argument("--title", required=True, help="任务内容与验收标准")
    tta.add_argument("--agent", required=True, help="负责的智能体编号（原本负责该模块的智能体），如 AGENT-001")
    tta.add_argument("--scope", action="append", metavar="路径", help="任务范围（默认=该智能体专属范围；不得超出）")
    tta.add_argument("--id", default=None, help="任务编号（默认自动 TASK-001…）")
    tta.add_argument("--note", default="", help="备注")
    tta.set_defaults(func=cmd_team_task_add)
    tts = ttsub.add_parser("status", help="主代理审核后更新任务状态；不满意时设为 changes_requested 发回原负责智能体重新设计或修改，并把状态快照发给对应智能体")
    tts.add_argument("root", help="项目根目录")
    tts.add_argument("task_id", help="任务编号，如 TASK-001")
    tts.add_argument("--status", choices=list(TEAM_TASK_STATUSES), required=True, help="任务状态")
    tts.add_argument("--note", default="", help="审核意见/阻塞原因/完成依据（设为 changes_requested/blocked/done 时必填）")
    tts.set_defaults(func=cmd_team_task_status)

    tss = tsub.add_parser("snapshot", help="负责智能体提交任务状态快照（主代理汇总到 state.md；非负责智能体写入视为越权）")
    tss.add_argument("root", help="项目根目录")
    tss.add_argument("task_id", help="任务编号")
    tss.add_argument("--agent", required=True, help="提交快照的智能体编号（必须是对应任务的负责智能体）")
    tss.add_argument("--summary", required=True, help="当前进展/产出/结论")
    tss.add_argument("--status", choices=list(TEAM_TASK_STATUSES), default=None, help="同时更新任务状态（默认按摘要推进为 in_progress/blocked）")
    tss.add_argument("--file", action="append", metavar="文件", help="本次涉及的产出文件（必须在该智能体专属范围内，可重复）")
    tss.add_argument("--next", default="", help="下一步计划")
    tss.add_argument("--blocker", default="", help="阻塞原因（填写且未显式指定 --status 时状态改为 blocked）")
    tss.set_defaults(func=cmd_team_snapshot)

    tb = tsub.add_parser("bug", help="把 Bug 派发给负责该范围的原专属智能体")
    tbsub = tb.add_subparsers(dest="team_bug_command", required=True)
    tba = tbsub.add_parser("assign", help="派发未修复 Bug 给原负责其文件范围的智能体")
    tba.add_argument("root", help="项目根目录")
    tba.add_argument("bug_id", help="Bug 编号，如 BUG-001")
    tba.add_argument("--agent", required=True, help="负责的智能体编号（原本负责该模块的智能体）")
    tba.add_argument("--task", default="", help="关联任务编号（须归属同一智能体）")
    tba.add_argument("--note", default="", help="派发说明")
    tba.set_defaults(func=cmd_team_bug_assign)

    ts = tsub.add_parser("status", help="查看团队配置、智能体、任务快照与 Bug 派发")
    ts.add_argument("root", help="项目根目录")
    ts.add_argument("--json", dest="json_output", action="store_true", help="输出 team.json 内容")
    ts.set_defaults(func=cmd_team_status)

    p = sub.add_parser("cleanup", help="交付阶段清理碎片/测试文件：必须用户确认（宜开始时提前问清）→ 压缩（过大分卷）→ 移入回收站（目前仅 Windows 支持移入回收站）")
    p.add_argument("root", help="项目根目录")
    p.add_argument("--target", action="append", required=True, metavar="路径", help="待清理的项目内文件或文件夹相对路径（可重复）")
    p.add_argument("--confirm-user", dest="confirm_user", default="", help="用户明确同意清理的原话（开始时已问清的可用当时答复）；未提供时拒绝清理并提示先询问用户")
    p.add_argument("--archive", default="", help="压缩包路径（项目内，默认 <系统管理文件夹>/cleanup/cleanup_<时间>.zip）")
    p.add_argument("--part-size-mb", dest="part_size_mb", type=int, default=0, help="分卷大小 MB（0=不分卷；超过则拆成多个 zip 分卷）")
    p.add_argument("--dry-run", action="store_true", help="预演：列出待清理文件、总大小与压缩包位置，不执行清理")
    p.set_defaults(func=cmd_cleanup)

    p = sub.add_parser("locate", help="按关键词定位相关文件、文件夹、改动记录、Bug 与自动验证检查")
    p.add_argument("root", help="项目根目录")
    p.add_argument("terms", nargs="+", help="一个或多个关键词（全部命中才匹配）")
    p.add_argument("--limit", type=int, default=30, help="每类最多显示条数（默认 30）")
    p.add_argument("--json", dest="json_output", action="store_true", help="输出 JSON")
    p.set_defaults(func=cmd_locate)

    p = sub.add_parser("audit", help="审计工作区：快照、留痕、改动记录、Bug、自动验证、文件夹、工具扫描、占位标记、样张闸门与团队分工")
    p.add_argument("root", help="项目根目录")
    p.add_argument("--strict", action="store_true", help="严格模式：警告也计为失败")
    p.add_argument("--json", dest="json_output", action="store_true", help="输出 JSON 结果")
    p.set_defaults(func=cmd_audit)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = args.func(args)
        return int(result or 0)
    except WorkspaceError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("已中断", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())

