import unittest

from test_framework import WorkflowTests


class NpmPreflightTests(unittest.TestCase):
    setUp = WorkflowTests.setUp
    mock = WorkflowTests.mock
    run_script = WorkflowTests.run_script

    def preflight(self, revision="89c43f564422a78bd0732046b636cbcd5e566b03", dirty=""):
        self.env.update(REVISION=revision, DIRTY=dirty)
        for component in ("backend", "frontend"):
            directory = self.root / component
            directory.mkdir(exist_ok=True)
            (directory / "yarn.lock").write_text("test lock")
        self.mock("git", '''
case "$3" in
  rev-parse) printf '%s\n' "$REVISION" ;;
  status) printf '%s\n' "$DIRTY" ;;
esac
''')
        return self.run_script("bash", "lxc/nginx-proxy-manager-preflight.sh", str(self.root))

    def test_wrong_revision_and_dirty_source_fail_closed(self):
        for revision, dirty in (("invalid", ""), ("89c43f564422a78bd0732046b636cbcd5e566b03", " M backend/index.js")):
            result = self.preflight(revision, dirty)
            self.assertEqual(result.returncode, 1, result)
            self.assertIn("Expected a clean upstream", result.stderr)

    def test_present_dependencies_still_require_smoke_test(self):
        for command, body in (
            ("node", "echo v24.23.0"),
            ("yarn", "echo 1.22.22"),
            ("make", "exit 99"),
            ("g++", "exit 99"),
            ("python3", "exit 99"),
            ("nginx", "exit 99"),
            ("certbot", "exit 99"),
        ):
            self.mock(command, body)
        result = self.preflight()
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("Native runtime compatibility is still unverified", result.stdout)


if __name__ == "__main__":
    unittest.main(defaultTest="NpmPreflightTests")
