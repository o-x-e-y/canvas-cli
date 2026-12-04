import json
import os
from pathlib import Path

from canvas_cli.api import get, get_all
from canvas_cli.courses import current_courses, label, print_courses, resolve

STATE_HOME = os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")
STATE_PATH = Path(STATE_HOME, "canvas-feedback.json")


def assessment(submission):
    assignment = submission["assignment"]
    lines = []
    if submission["grade"]:
        lines.append(f"Grade: {submission['grade']}")
    criteria = {c["id"]: c for c in assignment.get("rubric", [])}
    for criterion_id, rated in (submission.get("rubric_assessment") or {}).items():
        criterion = criteria.get(criterion_id)
        if not criterion:
            continue
        ratings = {r["id"]: r["description"] for r in criterion["ratings"]}
        # Unrated criteria still carry a rating_id, just no points
        if rated.get("points") is None:
            rating = "not rated"
        else:
            rating = ratings.get(rated.get("rating_id"), f"{rated['points']:g} points")
        line = f"{criterion['description'].strip()}: {rating}"
        if rated.get("comments"):
            line += f" ({rated['comments']})"
        lines.append(line)
    return "\n".join(lines)


def feedback(me, courses):
    for course in courses:
        submissions = get_all(
            f"/courses/{course['id']}/students/submissions",
            per_page=100,
            **{
                "student_ids[]": "self",
                "include[]": ["submission_comments", "rubric_assessment", "assignment"],
            },
        )
        for submission in submissions:
            title = f"{course['name']}: {submission['assignment']['name']}"
            for comment in submission.get("submission_comments", []):
                if comment["author_id"] != me:
                    yield (
                        f"comment:{comment['id']}",
                        comment["created_at"],
                        title,
                        f"{comment['author_name']}: {comment['comment']}",
                    )
            if submission["graded_at"]:
                yield (
                    f"assessed:{submission['id']}:{submission['graded_at']}",
                    submission["graded_at"],
                    title,
                    "Assessed\n" + assessment(submission),
                )


def run(args):
    if args.course:
        course = resolve(args.course, "feedback")
        courses = [{"id": course.id, "name": course.name}]
    else:
        courses = current_courses(enrollment_type="student")
    if not courses:
        print("No running courses.")
        return
    print_courses([label(c["id"], c["name"]) for c in courses])
    read = set(json.loads(STATE_PATH.read_text())) if STATE_PATH.exists() else set()
    items = sorted(feedback(get("/users/self")["id"], courses), key=lambda item: item[1])

    which = "read" if args.read else "unread" if args.unread or not args.last else None
    shown = [item for item in items if which is None or (item[0] in read) == (which == "read")]
    if args.last:
        shown = shown[-args.last :]
    if not shown:
        print(f"No {which} feedback." if which else "No feedback.")
        return
    for key, _, title, body in shown:
        unread = "  (unread)" if which is None and key not in read else ""
        print(f"{title}{unread}\n{body}\n")
    marked = {key for key, *_ in shown} - read
    if args.mark_read and marked:
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        STATE_PATH.write_text(json.dumps(sorted(read | marked)))
        print(f"Marked {len(marked)} as read.")
