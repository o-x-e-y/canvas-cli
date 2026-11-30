import pytest
from conftest import COURSE, body, calls, run

from canvas_cli import assignment as assignment_module

RATINGS = [
    {
        "id": "r1",
        "criterion_id": "c1",
        "description": "Good",
        "long_description": None,
        "points": 4,
    },
    {
        "id": "r2",
        "criterion_id": "c1",
        "description": "Poor",
        "long_description": None,
        "points": 0,
    },
]
ANALYSIS = {
    "id": "c1",
    "description": "Analysis-S2",
    "long_description": "Investigates.",
    "points": 4,
    "mastery_points": 3,
    "ignore_for_scoring": False,
    "learning_outcome_id": 501,
    "ratings": RATINGS,
}
ADVISE = {**ANALYSIS, "id": "c2", "description": "Advise-S2", "learning_outcome_id": 502}
PS2 = {
    "id": 503,
    "title": "PS-2",
    "description": "Professional standard.",
    "points_possible": 4,
    "mastery_points": 3,
    "ratings": [{"description": "Good", "points": 4}],
}
RUBRIC_URL = f"{COURSE}/rubrics/90"
SUBMISSIONS = f"{COURSE}/assignments/11/submissions"
ASSOCIATIONS = f"{COURSE}/rubric_associations"


def plan(**fields):
    return {
        "id": 11,
        "name": "Plan",
        "rubric_settings": {"id": 90, "title": "Plan rubric", "hide_points": False},
        **fields,
    }


def association(id, assignment_id, purpose="grading", type="Assignment"):
    return {
        "id": id,
        "association_type": type,
        "association_id": assignment_id,
        "purpose": purpose,
    }


def course_rubric(*criteria, associations=None):
    return {
        "id": 90,
        "title": "Plan rubric",
        "hide_score_total": False,
        "data": list(criteria),
        "associations": associations or [association(300, 11)],
    }


def setup(canvas, rubric=None, assessed=(), assignment=None):
    canvas.get(f"{COURSE}/assignments/11", json=assignment or plan())
    canvas.get(f"{COURSE}/assignments", json=[assignment or plan(), {"id": 12, "name": "Retro"}])
    canvas.get(RUBRIC_URL, json=rubric or course_rubric(ANALYSIS, ADVISE))
    canvas.get(SUBMISSIONS, json=[{"rubric_assessment": a} for a in assessed] + [{}])
    canvas.get(
        f"{COURSE}/outcome_group_links",
        json=[
            {"outcome": {**PS2, "id": 501, "title": "Analysis-S2"}},
            {"outcome": {**PS2, "id": 502, "title": "Advise-S2 "}},
            {"outcome": PS2},
        ],
    )
    canvas.get(f"{COURSE}/rubrics", json=[])
    canvas.put(RUBRIC_URL, json={"rubric": {"id": 90}})
    canvas.post(ASSOCIATIONS, json={})
    canvas.delete(f"{ASSOCIATIONS}/300", json={})


def sent_criteria(canvas):
    return list(body(calls(canvas, "PUT", RUBRIC_URL)[0])["rubric"]["criteria"].values())


def writes(canvas):
    return [c for c in canvas.calls if c.request.method != "GET"]


def no_terminal(monkeypatch):
    monkeypatch.setattr(assignment_module.sys.stdin, "isatty", lambda: False)


ASSESSED = {"c1": {"rating_id": "r1", "points": 4}, "c2": {"rating_id": "r2"}}


def test_show_lists_criteria_sharing_and_assessments(personal, capsys):
    shared = course_rubric(
        {**ANALYSIS, "description": "KPI1: Analysis"},
        {**ADVISE, "learning_outcome_id": None},
        associations=[
            association(300, 11),
            association(301, 12),
            association(302, 7, purpose="bookmark", type="Course"),
        ],
    )
    setup(personal, shared, assessed=[ASSESSED])

    run("rubric", "--id", "11")

    out = capsys.readouterr().out
    assert 'Rubric: "Plan rubric" (id: 90)' in out
    assert "  KPI1: Analysis  (outcome Analysis-S2, id: 501)\n" in out
    assert "  Advise-S2  (no outcome)\n" in out
    assert 'Also on: "Retro" (id: 12)\n' in out
    assert "Assessed in 1 submission." in out
    assert not writes(personal)


def test_show_without_a_rubric(personal, capsys):
    setup(personal, assignment=plan(rubric_settings=None))

    run("rubric", "--name", "Plan")

    assert "No rubric." in capsys.readouterr().out


def test_add_keeps_the_existing_criteria_and_needs_no_confirmation(personal, monkeypatch):
    no_terminal(monkeypatch)
    setup(personal, assessed=[ASSESSED])

    run("rubric", "--id", "11", "--add", "PS-2")

    put = body(calls(personal, "PUT", RUBRIC_URL)[0])
    assert put["rubric_association_id"] == 300
    assert put["rubric"]["title"] == "Plan rubric"
    first, second, added = sent_criteria(personal)
    assert first == {
        "id": "c1",
        "description": "Analysis-S2",
        "long_description": "Investigates.",
        "points": 4,
        "mastery_points": 3,
        "ignore_for_scoring": False,
        "learning_outcome_id": 501,
        "ratings": {
            "0": {"id": "r1", "description": "Good", "points": 4},
            "1": {"id": "r2", "description": "Poor", "points": 0},
        },
    }
    assert second["id"] == "c2"
    assert added["learning_outcome_id"] == 503
    assert "id" not in added


def test_add_skips_an_outcome_that_is_already_a_criterion(personal, capsys):
    setup(personal)

    run("rubric", "--id", "11", "--add", "Analysis-S2,PS-2")

    assert [c["learning_outcome_id"] for c in sent_criteria(personal)] == [501, 502, 503]
    assert "Analysis-S2 is already a criterion; skipped." in capsys.readouterr().out


def test_add_that_changes_nothing_writes_nothing(personal, capsys):
    setup(personal)

    run("rubric", "--id", "11", "--add", "Analysis-S2")

    assert "nothing changed" in capsys.readouterr().out
    assert not writes(personal)


def test_add_without_a_rubric_creates_one(personal):
    setup(personal, assignment=plan(rubric_settings=None))
    personal.post(f"{COURSE}/rubrics", json={"rubric": {"id": 91}})

    run("rubric", "--id", "11", "--add", "PS-2")

    created = body(calls(personal, "POST", f"{COURSE}/rubrics")[0])
    assert created["rubric"]["title"] == "Plan"
    assert created["rubric"]["criteria"]["0"]["learning_outcome_id"] == 503
    assert created["rubric_association"]["association_id"] == 11


def test_remove_by_title_and_outcome_id(personal):
    setup(
        personal,
        course_rubric(
            ANALYSIS,
            ADVISE,
            {**ANALYSIS, "id": "c3", "description": "X", "learning_outcome_id": 509},
        ),
    )

    run("rubric", "--id", "11", "--remove", "Advise-S2,509")

    assert [c["id"] for c in sent_criteria(personal)] == ["c1"]


def test_remove_an_unknown_criterion_changes_nothing(personal):
    setup(personal)

    with pytest.raises(
        SystemExit, match="Not a criterion.*: PS-2. Its criteria: Analysis-S2, Advise-S2"
    ):
        run("rubric", "--id", "11", "--remove", "PS-2")
    assert not writes(personal)


def test_remove_every_criterion_points_at_detach(personal):
    setup(personal)

    with pytest.raises(SystemExit, match="--detach"):
        run("rubric", "--id", "11", "--remove", "Analysis-S2,Advise-S2")
    assert not writes(personal)


def test_removing_assessed_criteria_without_a_terminal_needs_yes(personal, monkeypatch):
    no_terminal(monkeypatch)
    setup(personal, assessed=[ASSESSED])

    with pytest.raises(SystemExit) as exit:
        run("rubric", "--id", "11", "--remove", "Analysis-S2")
    message = str(exit.value)
    assert '1 submission on "Plan" is assessed' in message
    assert "Analysis-S2 (rated in 1)" in message
    assert "Pass --yes" in message
    assert not writes(personal)

    run("rubric", "--id", "11", "--remove", "Analysis-S2", "--yes")
    assert [c["id"] for c in sent_criteria(personal)] == ["c2"]


def test_removing_assessed_criteria_answered_no_changes_nothing(personal, monkeypatch, capsys):
    monkeypatch.setattr(assignment_module.sys.stdin, "isatty", lambda: True)
    questions = []
    monkeypatch.setattr("builtins.input", lambda q: questions.append(q) or "n")
    setup(personal, assessed=[ASSESSED])

    run("rubric", "--id", "11", "--remove", "Advise-S2")

    assert "Advise-S2 (rated in 0)" in questions[0]
    assert "Nothing changed." in capsys.readouterr().out
    assert not writes(personal)


def test_a_shared_rubric_is_not_edited_for_everyone(personal, capsys):
    shared = course_rubric(ANALYSIS, associations=[association(300, 11), association(301, 12)])
    setup(personal, shared)
    personal.replace("PUT", RUBRIC_URL, json={"rubric": {"id": 95}})

    run("rubric", "--id", "11", "--add", "PS-2")

    put = body(calls(personal, "PUT", RUBRIC_URL)[0])
    assert put["rubric_association_id"] == 300
    assert put["rubric"]["title"] == "Plan"
    out = capsys.readouterr().out
    assert '"Plan rubric" is also on "Retro" (id: 12), so "Plan" now has its own rubric' in out
    assert "(id: 95)" in out


def test_set_outcomes_keeps_the_criteria_it_shares(personal):
    setup(personal)

    run("rubric", "--id", "11", "--set", "PS-2,Advise-S2", "--yes")

    criteria = sent_criteria(personal)
    assert criteria[0]["learning_outcome_id"] == 503
    assert "id" not in criteria[0]
    assert criteria[1]["id"] == "c2"
    assert len(criteria) == 2


def test_set_to_the_same_outcomes_changes_nothing(personal, capsys):
    setup(personal)

    run("rubric", "--id", "11", "--set", "Analysis-S2,Advise-S2")

    assert "already has exactly these criteria" in capsys.readouterr().out
    assert not writes(personal)


def test_set_by_title_bookmarks_the_old_rubric_before_replacing_it(personal):
    setup(personal)
    personal.replace("GET", f"{COURSE}/rubrics", json=[{"id": 80, "title": "Shared"}])

    run("rubric", "--id", "11", "--set", "Shared")

    bookmark, attach = (
        body(c)["rubric_association"] for c in calls(personal, "POST", ASSOCIATIONS)
    )
    assert bookmark == {
        "rubric_id": 90,
        "association_type": "Course",
        "association_id": 7,
        "purpose": "bookmark",
    }
    assert attach["rubric_id"] == 80
    assert attach["association_id"] == 11
    assert attach["purpose"] == "grading"


def test_set_by_title_of_the_current_rubric_changes_nothing(personal, capsys):
    setup(personal)
    personal.replace("GET", f"{COURSE}/rubrics", json=[{"id": 90, "title": "Plan rubric"}])

    run("rubric", "--id", "11", "--set", "Plan rubric")

    assert "already has" in capsys.readouterr().out
    assert not writes(personal)


def test_set_by_title_on_an_assessed_assignment_needs_yes(personal, monkeypatch):
    no_terminal(monkeypatch)
    setup(personal, assessed=[ASSESSED])
    personal.replace("GET", f"{COURSE}/rubrics", json=[{"id": 80, "title": "Shared"}])

    with pytest.raises(SystemExit, match="deletes the outcome results.*Pass --yes"):
        run("rubric", "--id", "11", "--set", "Shared")
    assert not writes(personal)


def test_detach_keeps_the_rubric_in_the_course(personal, capsys):
    setup(personal)

    run("rubric", "--id", "11", "--detach")

    assert [c.request.method for c in writes(personal)] == ["POST", "DELETE"]
    assert (
        body(calls(personal, "POST", ASSOCIATIONS)[0])["rubric_association"]["purpose"]
        == "bookmark"
    )
    assert "stays in the course" in capsys.readouterr().out


@pytest.mark.parametrize(
    "other",
    [association(301, 12), association(302, 7, purpose="bookmark", type="Course")],
)
def test_detach_needs_no_bookmark_when_something_else_keeps_it(personal, other):
    setup(personal, course_rubric(ANALYSIS, associations=[association(300, 11), other]))

    run("rubric", "--id", "11", "--detach")

    assert [c.request.method for c in writes(personal)] == ["DELETE"]


def test_detach_on_an_assessed_assignment_needs_yes(personal, monkeypatch):
    no_terminal(monkeypatch)
    setup(personal, assessed=[ASSESSED])

    with pytest.raises(SystemExit, match="takes those assessments off.*Pass --yes"):
        run("rubric", "--id", "11", "--detach")
    assert not writes(personal)


def test_a_refused_save_is_passed_on(personal):
    setup(personal)
    personal.replace(
        "PUT",
        RUBRIC_URL,
        json={
            "error": True,
            "messages": ["This rubric removes criterions that have learning outcome results"],
        },
    )

    with pytest.raises(SystemExit) as exit:
        run("rubric", "--id", "11", "--remove", "Advise-S2")
    message = str(exit.value)
    assert "Canvas refused the change: This rubric removes criterions" in message
    assert "while updating the rubric" in message
