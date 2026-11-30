{
  lib,
  python3Packages,
}:

python3Packages.buildPythonApplication {
  pname = "canvas-cli";
  version = "0.1.0";
  pyproject = true;

  src = lib.cleanSource ../.;

  build-system = [ python3Packages.hatchling ];

  dependencies = [ python3Packages.requests ];

  nativeCheckInputs = with python3Packages; [
    pytestCheckHook
    responses
  ];

  pythonImportsCheck = [ "canvas_cli" ];

  meta = {
    description = "Command-line client for students on Canvas LMS: hand-ins, deadlines, outcome standing and feedback";
    longDescription = ''
      canvas creates proof-of-work assignments with outcome rubrics in a
      personal course and hands files in, shows the standing on each learning
      outcome, and reports new comments and assessments on submissions.
    '';
    license = lib.licenses.mit;
    mainProgram = "canvas";
    platforms = lib.platforms.all;
  };
}
