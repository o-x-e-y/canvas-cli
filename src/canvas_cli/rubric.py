from canvas_cli.api import Error, delete, get, get_all, post, put
from canvas_cli.assignment import (
    assignment_by,
    confirm,
    course_outcomes,
    existing_rubric,
    grading_association,
    rubric_criteria,
    step,
)
from canvas_cli.courses import resolve

CRITERION_FIELDS = (
    "id",
    "description",
    "long_description",
    "points",
    "learning_outcome_id",
    "mastery_points",
    "ignore_for_scoring",
    "criterion_use_range",
)
RATING_FIELDS = ("id", "description", "long_description", "points")


def split(value):
    return [part.strip() for part in value.split(",") if part.strip()]


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def attached(course, assignment):
    settings = assignment.get("rubric_settings")
    if not settings:
        return None
    return get(f"{course.url}/rubrics/{settings['id']}", **{"include[]": "associations"})


def grading(rubric):
    return [
        a
        for a in rubric.get("associations") or []
        if a["association_type"] == "Assignment" and a["purpose"] == "grading"
    ]


def own_association(rubric, assignment):
    for association in grading(rubric):
        if association["association_id"] == assignment["id"]:
            return association
    raise Error(
        f'Canvas lists no grading association between "{rubric["title"]}" and '
        f'"{assignment["name"]}".'
    )


def other_assignments(course, rubric, assignment):
    ids = [a["association_id"] for a in grading(rubric) if a["association_id"] != assignment["id"]]
    if not ids:
        return []
    names = {a["id"]: a["name"] for a in get_all(f"{course.url}/assignments", per_page=100)}
    return [f'"{names.get(i, "?")}" (id: {i})' for i in ids]


def assessments(course, assignment):
    submissions = get_all(
        f"{course.url}/assignments/{assignment['id']}/submissions",
        per_page=100,
        **{"include[]": "rubric_assessment"},
    )
    return [s["rubric_assessment"] for s in submissions if s.get("rubric_assessment")]


def editable(criterion):
    body = {k: criterion[k] for k in CRITERION_FIELDS if criterion.get(k) is not None}
    body["ratings"] = {
        str(i): {k: rating[k] for k in RATING_FIELDS if rating.get(k) is not None}
        for i, rating in enumerate(criterion["ratings"])
    }
    return body


def indexed(criteria):
    return {str(i): criterion for i, criterion in enumerate(criteria)}


def refused(result):
    # The rubrics endpoint answers a failed save with 200 and an error body
    if isinstance(result, dict) and result.get("error"):
        raise Error(
            "Canvas refused the change: " + "; ".join(map(str, result.get("messages") or []))
        )
    return result


def titles(criteria):
    return ", ".join(c["description"].strip() for c in criteria)


def guard(yes, assignment, assessed, consequence):
    if not assessed:
        return True
    n = len(assessed)
    what = (
        f'{plural(n, "submission")} on "{assignment["name"]}" '
        f"{'is' if n == 1 else 'are'} assessed with this rubric; {consequence}"
    )
    if confirm(yes, f"{what}. Go ahead?", f"{what}. Pass --yes to go ahead."):
        return True
    print("Nothing changed.")
    return False


def dropping(assessed, dropped):
    rated = [
        f"{c['description'].strip()} (rated in "
        f"{sum(1 for a in assessed if (a.get(c['id']) or {}).get('points') is not None)})"
        for c in dropped
    ]
    return f"removing {', '.join(rated)} loses those ratings"


def keep_in_course(course, rubric, assignment):
    """Canvas deletes a rubric when its last grading association goes and no
    bookmark keeps it in the course."""
    others = [a for a in grading(rubric) if a["association_id"] != assignment["id"]]
    if others or any(a["purpose"] == "bookmark" for a in rubric.get("associations") or []):
        return
    with step("keeping the rubric in the course"):
        post(
            f"{course.url}/rubric_associations",
            {
                "rubric_association": {
                    "rubric_id": rubric["id"],
                    "association_type": "Course",
                    "association_id": course.id,
                    "purpose": "bookmark",
                }
            },
        )


def create(course, assignment, criteria):
    with step("adding the rubric"):
        refused(
            post(
                f"{course.url}/rubrics",
                {
                    "rubric": {"title": assignment["name"], "criteria": indexed(criteria)},
                    "rubric_association": grading_association(assignment["id"]),
                },
            )
        )
    print(f"Rubric added: {titles(criteria)}")


def change(args, course, assignment, rubric, criteria, dropped):
    if dropped:
        assessed = assessments(course, assignment)
        if not guard(args.yes, assignment, assessed, dropping(assessed, dropped)):
            return
    association = own_association(rubric, assignment)
    others = other_assignments(course, rubric, assignment)
    title = assignment["name"] if others else rubric["title"]
    with step("giving it its own rubric" if others else "updating the rubric"):
        result = refused(
            put(
                f"{course.url}/rubrics/{rubric['id']}",
                {
                    "rubric_association_id": association["id"],
                    "rubric": {
                        "title": title,
                        "criteria": indexed(criteria),
                        "hide_score_total": rubric.get("hide_score_total"),
                        "hide_points": assignment["rubric_settings"].get("hide_points"),
                    },
                },
            )
        )
    if others:
        print(
            f'"{rubric["title"]}" is also on {", ".join(others)}, so "{assignment["name"]}" '
            f'now has its own rubric, "{title}" (id: {result["rubric"]["id"]}); the others '
            "keep theirs."
        )
    print(f"Rubric updated: {titles(criteria)}")


def show(course, assignment, rubric):
    print(f'"{assignment["name"]}" (id: {assignment["id"]}) in {course.label}')
    if not rubric:
        print("No rubric.")
        return
    print(f'Rubric: "{rubric["title"]}" (id: {rubric["id"]})')
    outcomes = {}
    if any(c.get("learning_outcome_id") for c in rubric["data"]):
        outcomes = course_outcomes(course)
    for criterion in rubric["data"]:
        description = criterion["description"].strip()
        outcome_id = criterion.get("learning_outcome_id")
        if not outcome_id:
            print(f"  {description}  (no outcome)")
            continue
        title = (outcomes.get(outcome_id) or {}).get("title", "").strip()
        if title and title != description:
            print(f"  {description}  (outcome {title}, id: {outcome_id})")
        else:
            print(f"  {description}  (outcome id: {outcome_id})")
    others = other_assignments(course, rubric, assignment)
    print(f"Also on: {', '.join(others)}" if others else "On no other assignment.")
    assessed = assessments(course, assignment)
    print(
        f"Assessed in {plural(len(assessed), 'submission')}."
        if assessed
        else "No submission is assessed with it yet."
    )


def add(args, course, assignment, rubric):
    wanted = rubric_criteria(course, split(args.add), hint="").values()
    if not rubric:
        create(course, assignment, list(wanted))
        return
    present = {c.get("learning_outcome_id") for c in rubric["data"]}
    added = []
    for criterion in wanted:
        if criterion["learning_outcome_id"] in present:
            print(f"{criterion['description']} is already a criterion; skipped.")
        else:
            added.append(criterion)
    if not added:
        print("The rubric already has them; nothing changed.")
        return
    existing = [editable(c) for c in rubric["data"]]
    change(args, course, assignment, rubric, existing + added, [])


def remove(args, course, assignment, rubric):
    if not rubric:
        raise Error(f'"{assignment["name"]}" has no rubric.')
    dropped, unknown = [], []
    for wanted in split(args.remove):
        matches = [
            c
            for c in rubric["data"]
            if c["description"].strip() == wanted
            or (wanted.isdigit() and c.get("learning_outcome_id") == int(wanted))
        ]
        if not matches:
            unknown.append(wanted)
        dropped += [c for c in matches if c not in dropped]
    if unknown:
        raise Error(
            f'Not a criterion of "{rubric["title"]}": {", ".join(unknown)}. Its criteria: '
            f"{titles(rubric['data'])}"
        )
    kept = [editable(c) for c in rubric["data"] if c not in dropped]
    if not kept:
        raise Error("That would leave the rubric without criteria; --detach takes it off instead.")
    change(args, course, assignment, rubric, kept, dropped)


def set_rubric(args, course, assignment, rubric):
    value = args.set.strip()
    target = existing_rubric(course, value)
    if target:
        if rubric and rubric["id"] == target["id"]:
            print(f'"{assignment["name"]}" already has "{target["title"]}"; nothing changed.')
            return
        if rubric:
            consequence = (
                "replacing the rubric takes those assessments off the assignment and deletes "
                "the outcome results they gave"
            )
            if not guard(args.yes, assignment, assessments(course, assignment), consequence):
                return
            keep_in_course(course, rubric, assignment)
        with step("attaching the rubric"):
            post(
                f"{course.url}/rubric_associations",
                {
                    "rubric_association": {
                        "rubric_id": target["id"],
                        **grading_association(assignment["id"]),
                    }
                },
            )
        print(f'Attached "{target["title"]}".')
        return

    wanted = list(rubric_criteria(course, split(value)).values())
    if not rubric:
        create(course, assignment, wanted)
        return
    by_outcome = {
        c["learning_outcome_id"]: c for c in rubric["data"] if c.get("learning_outcome_id")
    }
    criteria = [
        editable(by_outcome[c["learning_outcome_id"]])
        if c["learning_outcome_id"] in by_outcome
        else c
        for c in wanted
    ]
    if [c.get("id") for c in criteria] == [c["id"] for c in rubric["data"]]:
        print("The rubric already has exactly these criteria; nothing changed.")
        return
    kept = {c.get("id") for c in criteria}
    dropped = [c for c in rubric["data"] if c["id"] not in kept]
    change(args, course, assignment, rubric, criteria, dropped)


def detach(args, course, assignment, rubric):
    if not rubric:
        print(f'"{assignment["name"]}" has no rubric; nothing to detach.')
        return
    consequence = "detaching the rubric takes those assessments off the assignment"
    if not guard(args.yes, assignment, assessments(course, assignment), consequence):
        return
    association = own_association(rubric, assignment)
    keep_in_course(course, rubric, assignment)
    with step("detaching the rubric"):
        delete(f"{course.url}/rubric_associations/{association['id']}")
    print(f'Detached "{rubric["title"]}"; the rubric stays in the course.')


def run(args):
    course = resolve(args.course, "rubric")
    assignment = assignment_by(course, args.id, args.name)
    rubric = attached(course, assignment)
    if args.add:
        add(args, course, assignment, rubric)
    elif args.remove:
        remove(args, course, assignment, rubric)
    elif args.set:
        set_rubric(args, course, assignment, rubric)
    elif args.detach:
        detach(args, course, assignment, rubric)
    else:
        show(course, assignment, rubric)
