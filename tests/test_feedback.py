import json

import pytest
from conftest import API, run

from canvas_cli import feedback

ME = 1
COURSE = {"id": 21, "name": "CMK", "term": {"end_at": "2099-01-01T00:00:00Z"}}
ENDED = {"id": 20, "name": "Old", "term": {"end_at": "2020-01-01T00:00:00Z"}}

CRITERION = {
    "id": "c1",
    "description": "Analysis-S2 ",
    "ratings": [
        {"id": "r1", "description": "Proficient"},
        {"id": "r2", "description": "Beginning"},
    ],
}


def submission(**fields):
    return {
        "id": 300,
        "grade": None,
        "graded_at": None,
        "assignment": {"name": "Plan", "rubric": [CRITERION]},
        "submission_comments": [],
        **fields,
    }


@pytest.fixture
def state(tmp_path, monkeypatch):
    path = tmp_path / "state.json"
    monkeypatch.setattr(feedback, "STATE_PATH", path)
    return path


def serve(canvas, *submissions):
    canvas.get(f"{API}/users/self", json={"id": ME})
    canvas.get(f"{API}/courses", json=[COURSE, ENDED])
    canvas.get(f"{API}/courses/21/students/submissions", json=list(submissions))


def comment(id, text, author_id=2, created_at="2026-10-01T10:00:00Z"):
    return {
        "id": id,
        "author_id": author_id,
        "author_name": "Teacher",
        "comment": text,
        "created_at": created_at,
    }


def test_prints_unread_comments_and_assessments(canvas, state, capsys):
    state.write_text(json.dumps(["comment:1"]))
    comments = [comment(1, "Old"), comment(2, "Mine", author_id=ME), comment(3, "New")]
    serve(
        canvas,
        submission(
            submission_comments=comments,
            grade="complete",
            graded_at="2026-11-01T10:00:00Z",
            rubric_assessment={"c1": {"rating_id": "r1", "points": 3, "comments": "clear"}},
        ),
    )

    run("feedback")

    assert capsys.readouterr().out == (
        "Course: general (CMK)\n\n"
        "CMK: Plan\nTeacher: New\n\n"
        "CMK: Plan\nAssessed\nGrade: complete\nAnalysis-S2: Proficient (clear)\n\n"
    )


def test_reading_does_not_mark_as_read(canvas, state, capsys):
    serve(canvas, submission(submission_comments=[comment(1, "Nice")]))

    run("feedback")
    run("feedback")

    assert capsys.readouterr().out.count("Teacher: Nice") == 2
    assert not state.exists()


def test_mark_read_marks_what_it_prints(canvas, state, capsys):
    state.write_text(json.dumps(["comment:9"]))
    serve(canvas, submission(submission_comments=[comment(1, "Nice")]))

    run("feedback", "--mark-read")
    run("feedback")

    out = capsys.readouterr().out
    assert "Teacher: Nice\n\nMarked 1 as read.\n" in out
    assert out.endswith("No unread feedback.\n")
    assert json.loads(state.read_text()) == ["comment:1", "comment:9"]


def test_last_n_shows_read_and_unread_oldest_first(canvas, state, capsys):
    state.write_text(json.dumps(["comment:2"]))
    comments = [
        comment(1, "First", created_at="2026-10-01T10:00:00Z"),
        comment(3, "Third", created_at="2026-10-03T10:00:00Z"),
        comment(2, "Second", created_at="2026-10-02T10:00:00Z"),
    ]
    serve(canvas, submission(submission_comments=comments))

    run("feedback", "-2")

    assert capsys.readouterr().out == (
        "Course: general (CMK)\n\n"
        "CMK: Plan\nTeacher: Second\n\n"
        "CMK: Plan  (unread)\nTeacher: Third\n\n"
    )
    assert json.loads(state.read_text()) == ["comment:2"]


def test_last_n_with_mark_read_marks_the_unread_ones_shown(canvas, state, capsys):
    state.write_text(json.dumps(["comment:2"]))
    comments = [
        comment(1, "First", created_at="2026-10-01T10:00:00Z"),
        comment(2, "Second", created_at="2026-10-02T10:00:00Z"),
        comment(3, "Third", created_at="2026-10-03T10:00:00Z"),
    ]
    serve(canvas, submission(submission_comments=comments))

    run("feedback", "-2", "--mark-read")

    assert capsys.readouterr().out.endswith("Marked 1 as read.\n")
    assert json.loads(state.read_text()) == ["comment:2", "comment:3"]


@pytest.mark.parametrize(
    ("argv", "shown"),
    [
        (["--read"], ["Second"]),
        (["--unread"], ["First", "Third"]),
        (["--unread", "-1"], ["Third"]),
    ],
)
def test_read_and_unread_pick_one_kind(canvas, state, capsys, argv, shown):
    state.write_text(json.dumps(["comment:2"]))
    comments = [
        comment(1, "First", created_at="2026-10-01T10:00:00Z"),
        comment(2, "Second", created_at="2026-10-02T10:00:00Z"),
        comment(3, "Third", created_at="2026-10-03T10:00:00Z"),
    ]
    serve(canvas, submission(submission_comments=comments))

    run("feedback", *argv)

    out = capsys.readouterr().out
    assert "(unread)" not in out
    assert [
        line.removeprefix("Teacher: ") for line in out.splitlines() if "Teacher" in line
    ] == shown


def test_says_which_kind_there_is_none_of(canvas, state, capsys):
    serve(canvas, submission(submission_comments=[comment(1, "Nice")]))

    run("feedback", "--read")

    assert capsys.readouterr().out.endswith("\nNo read feedback.\n")


def test_a_count_needs_its_dash(capsys):
    with pytest.raises(SystemExit):
        run("feedback", "5")
    assert "not a count like -5: 5" in capsys.readouterr().err


def test_unrated_criterion_keeps_its_rating_id_but_has_no_points():
    text = feedback.assessment(
        submission(grade=None, rubric_assessment={"c1": {"rating_id": "r2", "points": None}})
    )
    assert text == "Analysis-S2: not rated"


def test_no_running_courses_keeps_what_was_read(canvas, state, capsys):
    state.write_text(json.dumps(["comment:1"]))
    canvas.get(f"{API}/courses", json=[ENDED])

    run("feedback", "--mark-read")

    assert capsys.readouterr().out == "No running courses.\n"
    assert json.loads(state.read_text()) == ["comment:1"]
