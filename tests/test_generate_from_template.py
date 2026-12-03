import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest
import yaml
from packaging.specifiers import SpecifierSet
from packaging.version import Version
from sh import RunningCommand, git, nox, uv

from tests._utils import count_dirs_and_files
from tests.conftest import _clean_env


@pytest.mark.integration
@pytest.mark.smoke
def test_djereo_jinja_templates_converted(
    copier_copy: Callable[[dict], None],
    copier_input_data: dict,
    djereo_root_dir: Path,
    test_project_dir: Path,
):
    """Validate that generating a project converts Jinja templates to files."""
    copier_copy(
        {
            **copier_input_data,
            "is_github_project": True,
        }
    )

    template_files: list[Path] = [
        f.relative_to(djereo_root_dir / "template")
        for f in djereo_root_dir.rglob("*.jinja")
        if not f.name.startswith("{")
    ]

    def _transform_file_name(fname: str):
        fname = fname.replace("{{project_name}}", copier_input_data["project_name"])
        fname = fname.replace("{%if is_github_project%}.github{%endif%}", ".github")
        fname = fname.removesuffix(".jinja")
        return fname

    template_file_names: list[str] = [str(f) for f in template_files]
    template_file_names: list[str] = list(map(_transform_file_name, template_file_names))

    for file_name in template_file_names:
        expected_file_path = test_project_dir / file_name

        assert expected_file_path.exists(), (
            f"Expected file {expected_file_path} not found."
        )


@pytest.mark.integration
@pytest.mark.parametrize(
    ("is_github_project", "expected_directory_count", "expected_file_count"),
    [(True, 9, 23), (False, 8, 21)],
)
def test_is_github_project(
    is_github_project: bool,
    expected_directory_count: int,
    expected_file_count: int,
    test_project_dir: Path,
    copier_copy: Callable[[dict], None],
    copier_input_data: dict,
):
    copier_copy(
        {
            **copier_input_data,
            "is_github_project": is_github_project,
        },
        generate_dotenv=False,
    )

    num_dirs, num_files = count_dirs_and_files(test_project_dir)

    assert num_dirs == expected_directory_count
    assert num_files == expected_file_count


@pytest.mark.integration
def test_version_is_importable(
    install_test_project,
    test_project_name: str,
):
    from importlib.metadata import version

    assert version(test_project_name) == "0.0.0"


@pytest.mark.integration
@pytest.mark.smoke
def test_generated_project_django_version_range(
    copier_copy: Callable[[dict], None],
    copier_input_data: dict,
    test_project_dir: Path,
):
    django_version = "5.2"
    copier_copy(
        {
            **copier_input_data,
            "django_version": django_version,
        }
    )
    with open(test_project_dir / "pyproject.toml", "rb") as f:
        toml_data = tomllib.load(f)

    dependencies = toml_data["project"]["dependencies"]
    django_dependency = next(dep for dep in dependencies if dep.startswith("django>="))
    constraint = django_dependency.split("django", 1)[1]

    specifier_set = SpecifierSet(constraint)

    assert Version(django_version) in specifier_set, (
        f"Django version {django_version} does not satisfy the constraint {constraint}"
    )


@pytest.mark.integration
def test_generated_toml_is_valid(
    copier_copy: Callable[[dict], None],
    copier_input_data: dict,
    test_project_dir: Path,
):
    copier_copy(copier_input_data)

    toml_files = list(test_project_dir.rglob("*.toml"))
    assert toml_files, "No TOML files found in the generated project."

    for file_path in toml_files:
        try:
            with open(file_path, "rb") as f:  # must be binary for tomllib
                tomllib.load(f)
        except tomllib.TOMLDecodeError as e:
            pytest.fail(f"Invalid TOML file: {file_path}\nError: {e}")


@pytest.mark.integration
def test_generated_yaml_is_valid(
    copier_copy: Callable[[dict], None],
    copier_input_data: dict,
    test_project_dir: Path,
):
    copier_copy(copier_input_data)

    yaml_files = list(test_project_dir.rglob("*.yaml")) + list(
        test_project_dir.rglob("*.yml")
    )
    assert yaml_files, "No YAML files found in the generated project."

    for file_path in yaml_files:
        with open(file_path) as f:
            try:
                yaml.safe_load(f)
            except yaml.YAMLError as e:
                pytest.fail(f"Invalid YAML file: {file_path}\nError: {e}")


@pytest.mark.integration
@pytest.mark.smoke
def test_generated_project_tests_run_successfully(
    generated_project_postgres: Path,
):
    result: RunningCommand = nox(
        "--", "--parallel=1", _cwd=generated_project_postgres, _return_cmd=True
    )

    assert result.exit_code == 0, f"Nox failed:\n{result.stdout}\n{result.stderr}"


@pytest.mark.integration
def test_generated_e2e_uses_configurable_port_and_nested_axe_targets(
    copier_copy: Callable[[dict], None],
    copier_input_data: dict,
    test_project_dir: Path,
):
    copier_copy(copier_input_data)

    justfile = (test_project_dir / "justfile").read_text()
    conftest = (test_project_dir / "tests_e2e/conftest.py").read_text()
    accessibility = (test_project_dir / "tests_e2e/test_accessibility.py").read_text()
    auth = (test_project_dir / "tests_e2e/test_auth.py").read_text()

    assert '$E2E_PORT=""' in justfile
    assert 's.bind(("127.0.0.1", 0))' in justfile
    assert "E2E port ${E2E_PORT} is unavailable" in justfile
    assert "gunicorn --workers 1 --bind" in justfile
    assert 'BASE_URL="http://127.0.0.1:${E2E_PORT}"' in justfile
    assert 'env.str("BASE_URL", "http://127.0.0.1:8000")' in conftest
    assert "Django Debug Toolbar must be disabled during E2E" in conftest
    assert '" >> ".join' in accessibility
    assert 'page.locator("header nav > ul").get_by_text(email, exact=False)' in auth


@pytest.mark.integration
@pytest.mark.smoke
@pytest.mark.parametrize("frontend_features", [True, False])
def test_generated_project_pre_commit_hooks_run_successfully(
    copier_copy: Callable[[dict], None],
    copier_input_data: dict,
    test_project_dir: Path,
    frontend_features: bool,
):
    copier_copy(
        {
            **copier_input_data,
            "use_htmx": frontend_features,
            "use_django_waffle": frontend_features,
        }
    )

    config = tomllib.loads((test_project_dir / "pyproject.toml").read_text())
    hooks = tomllib.loads((test_project_dir / "prek.toml").read_text())
    hook_ids = {hook["id"] for repo in hooks["repos"] for hook in repo["hooks"]}
    assert "ty" in hook_ids
    assert "mypy" not in hook_ids
    assert "mypy" not in config["tool"]

    lock = tomllib.loads((test_project_dir / "uv.lock").read_text())
    packages = {package["name"] for package in lock["package"]}
    assert not packages & {"mypy", "django-stubs", "django-types"}

    env = _clean_env()
    uv("sync", "--frozen", "--quiet", _cwd=test_project_dir, _env=env)

    # prek will only run against files tracked by git
    git("init", _cwd=test_project_dir)
    git("add", ".", _cwd=test_project_dir)

    # ignore 'typos' as too noisy / picking up false positives in test context
    env["SKIP"] = "no-commit-to-branch,typos"
    prek_res = uv(
        "run",
        "prek",
        "run",
        "--all-files",
        _cwd=test_project_dir,
        _env=env,
        _return_cmd=True,
    )
    assert prek_res.exit_code == 0, (
        f"Pre-commit hooks failed:\n{prek_res.stdout}\n{prek_res.stderr}"
    )

    # Tests are executed, but ty should only report errors in application code.
    for directory in ("core/tests", "tests_e2e"):
        probe = test_project_dir / directory / "typing_probe.py"
        probe.write_text('quantity: int = "wrong"\n')
        git("add", str(probe), _cwd=test_project_dir)

    # Dynamic Django exceptions must not silence mistakes in ordinary Python.
    (test_project_dir / "typing_probe.py").write_text('quantity: int = "wrong"\n')
    git("add", "typing_probe.py", _cwd=test_project_dir)
    result = uv(
        "run",
        "prek",
        "run",
        "ty",
        "--all-files",
        _cwd=test_project_dir,
        _env=env,
        _ok_code=1,
        _return_cmd=True,
    )
    assert "invalid-assignment" in result.stdout.decode()
    assert "typing_probe.py" in result.stdout.decode()
    assert "core/tests/typing_probe.py" not in result.stdout.decode()
    assert "tests_e2e/typing_probe.py" not in result.stdout.decode()
