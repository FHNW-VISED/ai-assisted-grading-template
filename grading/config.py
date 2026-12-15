"""Load and validate config.json; enumerate the (student, Assignment, task, criterion) cells to grade."""
import json
from dataclasses import dataclass
from pathlib import Path


class ConfigError(ValueError):
    """Raised when config.json is missing required fields or is internally inconsistent."""


@dataclass(frozen=True)
class Criterion:
    code: str
    name: str
    heading_aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class Task:
    id: str
    name: str
    sheet: str
    criteria: tuple[str, ...]


@dataclass(frozen=True)
class Assignment:
    id: str
    label: str
    title: str
    workbook: str
    tasks: tuple[Task, ...]
    oral_exam: bool = True

    def task(self, task_id: str) -> Task:
        for t in self.tasks:
            if t.id == task_id:
                return t
        raise ConfigError(f"unknown task id in {self.id!r}: {task_id!r}")


@dataclass(frozen=True)
class Config:
    course: str
    scale: dict[str, str]
    criteria: tuple[Criterion, ...]
    assignments: tuple[Assignment, ...]
    paths: dict[str, str]
    feedback_language: str = "en"

    @property
    def score_range(self) -> tuple[int, int]:
        """Lowest and highest score a cell may get: the smallest and largest level in `scale`."""
        levels = [int(k) for k in self.scale]
        return min(levels), max(levels)

    @property
    def section_names(self) -> tuple[str, ...]:
        """Every criterion name and heading alias: the words that mark a section in a submission."""
        return tuple(n for c in self.criteria for n in (c.name, *c.heading_aliases))

    def criterion(self, code: str) -> Criterion:
        for c in self.criteria:
            if c.code == code:
                return c
        raise ConfigError(f"unknown criterion code: {code!r}")

    def assignment(self, assignment_id: str) -> Assignment:
        for assignment in self.assignments:
            if assignment.id == assignment_id:
                return assignment
        raise ConfigError(f"unknown assignment id: {assignment_id!r}")

    def locate_task(self, task_id: str, assignment_id: str | None = None) -> tuple[Assignment, Task]:
        """Find a task by id (task ids are globally unique). Returns its (Assignment, Task)."""
        assignments = [self.assignment(assignment_id)] if assignment_id is not None else self.assignments
        for assignment in assignments:
            for t in assignment.tasks:
                if t.id == task_id:
                    return assignment, t
        raise ConfigError(f"unknown task id: {task_id!r}")

    def task(self, task_id: str) -> Task:
        return self.locate_task(task_id)[1]


@dataclass(frozen=True)
class Cell:
    student: str
    assignment: str
    task: str
    criterion: str
    sheet: str
    assignment_label: str
    assignment_title: str
    task_name: str
    criterion_name: str
    submission_dir: Path
    criterion_page: str
    calibration_page: str
    task_page: str
    assignment_page: str
    criterion_aliases: tuple[str, ...] = ()


def cell_pages(
    assignment: Assignment, task: Task, comp: Criterion, repo_root: str | Path | None = None
) -> dict[str, str]:
    """The wiki note paths for one cell, by the vault naming convention (see PLAYBOOK / VAULT spec).

    Kept in lock-step with the Obsidian vault layout authored under wiki/.

    The criterion rubric is shared across Assignments (`wiki/criteria/<Criterion>.md`). A Assignment
    may specialize it with `wiki/<assignment.id>/criteria/<Criterion>.md`; when `repo_root` is given and
    that override file exists, it wins. Without `repo_root` the shared page is always returned.
    """
    base = f"wiki/{assignment.id}"
    cell_dir = f"{base}/cells/task {assignment.tasks.index(task) + 1} - {task.name}"
    criterion_page = f"wiki/criteria/{comp.name}.md"
    assignment_override = f"{base}/criteria/{comp.name}.md"
    if repo_root is not None and (Path(repo_root) / assignment_override).exists():
        criterion_page = assignment_override
    return {
        "assignment_page": f"{base}/{assignment.title}.md",
        "task_page": f"{base}/tasks/{task.name}.md",
        "criterion_page": criterion_page,
        "calibration_page": f"{cell_dir}/{task.name} · {comp.code}.md",
    }


def load_config(path: str | Path) -> Config:
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"config file not found: {path}")
    try:
        raw = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise ConfigError(f"config is not valid JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("config must be a JSON object")

    for key in ("course", "scale", "criteria", "assignments", "paths"):
        if key not in raw:
            raise ConfigError(f"config missing required field: {key!r}")

    if not isinstance(raw["course"], str) or not raw["course"]:
        raise ConfigError("'course' must be a non-empty string")
    if not isinstance(raw["scale"], dict) or not raw["scale"]:
        raise ConfigError("'scale' must be a non-empty object")
    if not all(str(k).lstrip("-").isdigit() for k in raw["scale"]):
        raise ConfigError("'scale' levels must be whole numbers, e.g. {\"0\": \"Fail\", \"3\": \"Excellent\"}")
    if not isinstance(raw["paths"], dict):
        raise ConfigError("'paths' must be an object")

    criteria = _parse_criteria(raw["criteria"])
    assignments = _parse_assignments(raw["assignments"], {c.code for c in criteria})

    return Config(
        course=raw["course"],
        scale={str(k): str(v) for k, v in raw["scale"].items()},
        criteria=criteria,
        assignments=assignments,
        paths={str(k): str(v) for k, v in raw["paths"].items()},
        feedback_language=str(raw.get("feedback_language", "en")),
    )


def _parse_criteria(items) -> tuple[Criterion, ...]:
    if not isinstance(items, list) or not items:
        raise ConfigError("'criteria' must be a non-empty array")
    criteria = []
    seen: set[str] = set()
    seen_names: set[str] = set()
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            raise ConfigError(f"criteria[{i}] must be an object")
        for field in ("code", "name"):
            if not item.get(field):
                raise ConfigError(f"criteria[{i}] missing field: {field!r}")
        code = item["code"]
        if code in seen:
            raise ConfigError(f"duplicate criterion code: {code!r}")
        seen.add(code)
        if item["name"] in seen_names:
            raise ConfigError(f"duplicate criterion name: {item['name']!r}")
        seen_names.add(item["name"])
        aliases = item.get("heading_aliases", [])
        if not isinstance(aliases, list) or not all(isinstance(a, str) and a for a in aliases):
            raise ConfigError(f"criteria[{i}].heading_aliases must be a list of non-empty strings")
        criteria.append(Criterion(code=code, name=item["name"], heading_aliases=tuple(aliases)))
    return tuple(criteria)


def _parse_assignments(items, valid_codes: set[str]) -> tuple[Assignment, ...]:
    if not isinstance(items, list) or not items:
        raise ConfigError("'assignments' must be a non-empty array")
    assignments = []
    seen_assignment: set[str] = set()
    seen_task: set[str] = set()
    seen_task_names: set[str] = set()
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            raise ConfigError(f"assignments[{i}] must be an object")
        for field in ("id", "label", "title", "workbook", "tasks"):
            if field not in item or not item[field]:
                raise ConfigError(f"assignments[{i}] missing field: {field!r}")
        assignment_id = item["id"]
        if assignment_id in seen_assignment:
            raise ConfigError(f"duplicate assignment id: {assignment_id!r}")
        seen_assignment.add(assignment_id)
        tasks = _parse_tasks(item["tasks"], valid_codes, assignment_id, seen_task, seen_task_names)
        oral_exam = item.get("oral_exam", True)
        if not isinstance(oral_exam, bool):
            raise ConfigError(f"assignments[{i}].oral_exam must be true or false")
        assignments.append(
            Assignment(
                id=assignment_id,
                label=item["label"],
                title=item["title"],
                workbook=item["workbook"],
                tasks=tasks,
                oral_exam=oral_exam,
            )
        )
    return tuple(assignments)


def _parse_tasks(
    items, valid_codes: set[str], assignment_id: str, seen_task: set[str], seen_names: set[str]
) -> tuple[Task, ...]:
    if not isinstance(items, list) or not items:
        raise ConfigError(f"assignments[{assignment_id}].tasks must be a non-empty array")
    tasks = []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            raise ConfigError(f"{assignment_id}.tasks[{i}] must be an object")
        for field in ("id", "name", "sheet", "criteria"):
            if field not in item or not item[field]:
                raise ConfigError(f"{assignment_id}.tasks[{i}] missing field: {field!r}")
        task_id = item["id"]
        if task_id in seen_task:
            raise ConfigError(f"duplicate task id (must be globally unique): {task_id!r}")
        seen_task.add(task_id)
        if item["name"] in seen_names:
            raise ConfigError(
                f"duplicate task name {item['name']!r}: task names must differ across the whole course, "
                "because the wiki pages are named after them (e.g. 'Essay 1 text', 'Essay 2 text')"
            )
        seen_names.add(item["name"])
        codes = item["criteria"]
        if not isinstance(codes, list):
            raise ConfigError(f"{assignment_id}.tasks[{i}].criteria must be an array")
        for code in codes:
            if code not in valid_codes:
                raise ConfigError(f"{assignment_id}.tasks[{i}] references unknown criterion: {code!r}")
        tasks.append(Task(id=task_id, name=item["name"], sheet=item["sheet"], criteria=tuple(codes)))
    return tuple(tasks)


def enumerate_cells(
    config: Config,
    students: list[str],
    assignment: str | None = None,
    task: str | None = None,
    criterion: list[str] | None = None,
    repo_root: str | Path | None = None,
) -> list[Cell]:
    if assignment is not None:
        config.assignment(assignment)  # validates existence
    if task is not None:
        config.locate_task(task, assignment)  # validates existence (within assignment if given)

    criterion_set: set[str] | None = None
    if criterion is not None:
        valid = {c.code for c in config.criteria}
        unknown = [code for code in criterion if code not in valid]
        if unknown:
            raise ConfigError(f"Unknown criterion codes: {unknown}")
        criterion_set = set(criterion)

    submissions_root = Path(config.paths["submissions"])
    selected_assignments = [config.assignment(assignment)] if assignment is not None else list(config.assignments)

    cells: list[Cell] = []
    for student in students:
        for mini in selected_assignments:
            for t in mini.tasks:
                if task is not None and t.id != task:
                    continue
                for code in t.criteria:
                    if criterion_set is not None and code not in criterion_set:
                        continue
                    comp = config.criterion(code)
                    pages = cell_pages(mini, t, comp, repo_root)
                    cells.append(
                        Cell(
                            student=student,
                            assignment=mini.id,
                            task=t.id,
                            criterion=code,
                            sheet=t.sheet,
                            assignment_label=mini.label,
                            assignment_title=mini.title,
                            task_name=t.name,
                            criterion_name=comp.name,
                            submission_dir=submissions_root / student / mini.id / t.id,
                            criterion_page=pages["criterion_page"],
                            calibration_page=pages["calibration_page"],
                            task_page=pages["task_page"],
                            assignment_page=pages["assignment_page"],
                            criterion_aliases=comp.heading_aliases,
                        )
                    )
    return cells
