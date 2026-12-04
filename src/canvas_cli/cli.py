import argparse
import re
import sys

from canvas_cli import announcements, assignment, courses, deadlines, feedback, outcomes, rubric
from canvas_cli.api import Error


def add_course(parser, help):
    # SUPPRESS rather than a default, here and on the root parser: a subparser
    # copies every attribute it has onto the namespace, so a default of None
    # would wipe out a -c given before the subcommand. The default course is
    # chosen after parsing, per subcommand.
    parser.add_argument("-c", "--course", default=argparse.SUPPRESS, help=help)


COURSE_HELP = "a nickname from the settings, a course id, or the course's full name"


def count(arg):
    # argparse reads -5 as a positional, since no option looks like a negative number
    if not re.fullmatch(r"-[1-9]\d*", arg):
        raise argparse.ArgumentTypeError(f"not a count like -5: {arg}")
    return int(arg[1:])


def parser():
    root = argparse.ArgumentParser(
        prog="canvas",
        description="Your own work on Canvas: proof-of-work assignments, hand-ins, your "
        "standing per learning outcome, deadlines, announcements and feedback. "
        "Settings live in ~/.config/canvas/settings.json; -c picks a course, and without it "
        "a command uses its default from the settings.",
    )
    add_course(root, COURSE_HELP)
    commands = root.add_subparsers(title="commands", required=True, metavar="COMMAND")

    create = commands.add_parser(
        "assignment",
        help="create or continue an assignment in a course you teach",
        description="Create an assignment, or continue the one with the same name: add what "
        "it is missing and submit --doc as a new attempt. It goes into the course's module "
        "from the settings, else its first module. Without --name, opens the editor from "
        "the settings, or $EDITOR, for a form.",
    )
    add_course(create, COURSE_HELP)
    create.add_argument("--name", help="assignment title")
    create.add_argument("--desc", default="", help="description, as HTML")
    create.add_argument(
        "--rubric",
        help="the title of one of the course's rubrics, or comma-separated learning outcomes "
        "by title or id, one criterion each, e.g. Analysis-S2,PL-1",
    )
    create.add_argument(
        "--doc",
        action="append",
        default=[],
        help="file to upload and submit; repeat for more files. Publishes the assignment",
    )
    create.add_argument(
        "--publish", action="store_true", help="publish the assignment without submitting anything"
    )
    create.add_argument(
        "--indent",
        type=int,
        help="indent of the module item; default from the course's settings, else 0",
    )
    create.add_argument(
        "--after",
        metavar="HEADER",
        help="place it at the end of the group under this module header, instead of at the "
        "end of the module",
    )
    create.set_defaults(run=assignment.run)

    hand_in = commands.add_parser(
        "hand-in",
        help="hand in to an existing assignment",
        description="Hand files, a URL or text in to an existing assignment. A course name "
        "that repeats across semesters means the newest one.",
    )
    add_course(hand_in, COURSE_HELP)
    which = hand_in.add_mutually_exclusive_group(required=True)
    which.add_argument("--name", help="the assignment's exact name")
    which.add_argument(
        "--id",
        type=int,
        help="the assignment's id, the number in its URL; it stays when the name changes",
    )
    what = hand_in.add_mutually_exclusive_group(required=True)
    what.add_argument(
        "--doc", action="append", help="file to upload and submit; repeat for more files"
    )
    what.add_argument("--url", help="a link, for assignments that take a website URL")
    what.add_argument("--text", help="HTML, for assignments that take a text entry")
    hand_in.set_defaults(run=assignment.run_hand_in)

    delete = commands.add_parser(
        "delete",
        help="delete an assignment",
        description="Delete an assignment, with any submission on it. It asks first, unless "
        "given --yes. It can be restored from the course's undelete page, which is printed.",
    )
    add_course(delete, COURSE_HELP)
    delete.add_argument("assignment", metavar="ID_OR_NAME")
    delete.add_argument("-y", "--yes", action="store_true", help="delete without asking")
    delete.set_defaults(run=assignment.run_delete)

    rubrics = commands.add_parser(
        "rubric",
        help="show or change the rubric on an existing assignment",
        description="Show an assignment's rubric: its criteria with their outcomes, the other "
        "assignments that use it, and whether a submission is assessed with it. With an action, "
        "change it: a rubric that other assignments share is never edited; the assignment gets "
        "its own copy instead. Removing or replacing criteria that a submission is assessed "
        "with asks first, unless given --yes. No rubric is ever deleted from the course.",
    )
    add_course(rubrics, COURSE_HELP)
    which = rubrics.add_mutually_exclusive_group(required=True)
    which.add_argument("--name", help="the assignment's exact name")
    which.add_argument("--id", type=int, help="the assignment's id, the number in its URL")
    action = rubrics.add_mutually_exclusive_group()
    action.add_argument(
        "--add",
        metavar="OUTCOMES",
        help="comma-separated learning outcomes by title or id, one new criterion each, "
        "e.g. PS-2; the existing criteria stay as they are",
    )
    action.add_argument(
        "--remove",
        metavar="CRITERIA",
        help="comma-separated criteria to remove, by title or outcome id",
    )
    action.add_argument(
        "--set",
        metavar="RUBRIC",
        help="replace the rubric: the title of one of the course's rubrics, or "
        "comma-separated learning outcomes as for --add",
    )
    action.add_argument(
        "--detach",
        action="store_true",
        help="take the rubric off the assignment; it stays in the course",
    )
    rubrics.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="remove or replace assessed criteria without asking",
    )
    rubrics.set_defaults(run=rubric.run)

    standing = commands.add_parser(
        "outcomes",
        help="your score per learning outcome and the work behind it",
        description="Show the current score on each learning outcome in a course and the "
        "assignments behind it: assessed ones with their score, '-' for a criterion left "
        "unrated, and '?' for ones whose rubric claims the outcome but that are not assessed "
        "yet.",
    )
    add_course(standing, COURSE_HELP)
    standing.set_defaults(run=outcomes.run)

    news = commands.add_parser(
        "feedback",
        help="feedback on your submissions that you haven't marked as read",
        description="Print feedback on your submissions that you haven't marked as read: "
        "comments from others and assessments, in every course that is still running, or "
        "only the one -c names, oldest first. With -N, the last N, read or not, with the "
        "unread ones marked. What is read is kept locally, not on Canvas.",
    )
    add_course(news, COURSE_HELP)
    news.add_argument(
        "last",
        nargs="?",
        type=count,
        metavar="-N",
        help="only the last N; read or not, unless --read or --unread says which",
    )
    which = news.add_mutually_exclusive_group()
    which.add_argument("--read", action="store_true", help="only feedback marked as read")
    which.add_argument(
        "--unread", action="store_true", help="only unread feedback, the default without -N"
    )
    news.add_argument("--mark-read", action="store_true", help="mark what is printed as read")
    news.set_defaults(run=feedback.run)

    due = commands.add_parser(
        "deadlines",
        help="what is due soon, and what is past due and missing",
        description="List what is due in the coming days across your courses, or only the "
        "one -c names, with whether you handed it in, and the assignments that are past due "
        "and missing. A hand-in, or a mark from `canvas done`, stops counting when the "
        "assignment is edited after it and before its due date: that is how a teacher reuses "
        "an assignment for the next sprint.",
    )
    add_course(due, COURSE_HELP)
    due.add_argument("--days", type=int, default=14, help="how far ahead to look (default 14)")
    due.set_defaults(run=deadlines.run)

    done = commands.add_parser(
        "done",
        help="mark an assignment done in your Canvas planner",
        description="Mark an assignment done in your own Canvas planner, the To Do checkbox "
        "on the website, so `canvas deadlines` counts it as handed in. For a hand-in that "
        "stopped counting because the teacher only fixed a typo. Nothing is submitted and "
        "the teacher sees nothing. Looks in every course that is still running, or only the "
        "one -c names.",
    )
    add_course(done, COURSE_HELP)
    done.add_argument("assignment", help="the assignment's exact name, or its id")
    done.set_defaults(run=deadlines.run_done)

    posts = commands.add_parser(
        "announcements",
        help="recent announcements, as text",
        description="Print the announcements of the past days in every course that is still "
        "running, or only the one -c names, oldest first.",
    )
    add_course(posts, COURSE_HELP)
    posts.add_argument("--days", type=int, default=14, help="how far back to look (default 14)")
    posts.add_argument(
        "--unread", action="store_true", help="only the ones you haven't read on Canvas"
    )
    posts.set_defaults(run=announcements.run)

    mark = commands.add_parser(
        "mark-read",
        help="mark announcements as read on Canvas",
        description="Mark announcements as read on Canvas, so `canvas announcements --unread` "
        "no longer lists them: the ones whose URLs are given, as `canvas announcements` "
        "prints them, or with --all every unread one of the past days in every course that "
        "is still running, or only the one -c names.",
    )
    add_course(mark, COURSE_HELP)
    mark.add_argument("urls", nargs="*", metavar="URL", help="an announcement's URL")
    mark.add_argument("--all", action="store_true", help="every unread announcement")
    mark.add_argument(
        "--days", type=int, default=14, help="with --all, how far back to look (default 14)"
    )
    mark.add_argument(
        "--min-age",
        type=float,
        default=3,
        metavar="MINUTES",
        help="with --all, leave announcements posted in the past minutes unread, since you "
        "probably haven't seen them yet (default 3)",
    )
    mark.set_defaults(run=announcements.run_mark_read)

    listing = commands.add_parser(
        "courses",
        help="your active courses, with ids, terms, roles and nicknames",
        description="List your active courses with their id, term, your roles and the "
        "nickname the settings give them, to update the settings when a semester starts.",
    )
    listing.set_defaults(run=courses.run)

    modules = commands.add_parser(
        "modules",
        help="a course's modules and their items",
        description="List a course's modules with their ids and items, indented as on "
        "Canvas, with each assignment's id for hand-in --id, and mark the one new "
        "assignments go into.",
    )
    add_course(modules, COURSE_HELP)
    modules.set_defaults(run=courses.run_modules)

    return root


def main(argv=None):
    args = parser().parse_args(argv)
    args.course = getattr(args, "course", None)
    try:
        args.run(args)
    except Error as error:
        sys.exit(f"Error: {error}")
