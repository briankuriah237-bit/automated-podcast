import unittest

from tools.guarded_self_improvement import patch_path_allowed, validate_patch


class AgentRepositoryPermissionTests(unittest.TestCase):
    def test_agent_can_write_project_source_tests_docs_and_web_assets(self):
        for path in (
            "tools/autonomous_documentary_orchestrator.py",
            "tests/test_story_pipeline.py",
            "docs/production-guide.md",
            "web/dashboard.js",
            "web/styles.css",
        ):
            with self.subTest(path=path):
                self.assertTrue(patch_path_allowed(path))

    def test_agent_cannot_write_workflow_permissions_secrets_or_model_guards(self):
        for path in (
            ".github/workflows/ai-self-improvement.yml",
            ".github/actions/security-check/action.yml",
            ".env",
            "config/openai_token.json",
            "tools/openai_studio_brain.py",
            "tools/openai_research_engine.py",
            "tools/guarded_self_improvement.py",
            "pyproject.toml",
            "release/archive.zip",
        ):
            with self.subTest(path=path):
                self.assertFalse(patch_path_allowed(path))

    def test_patch_can_span_general_source_and_new_regression_test(self):
        patch = """diff --git a/tools/demo.py b/tools/demo.py
index 1111111..2222222 100644
--- a/tools/demo.py
+++ b/tools/demo.py
@@ -1 +1,2 @@
 value = 1
+value += 1
diff --git a/tests/test_guarded_self_improvement.py b/tests/test_guarded_self_improvement.py
new file mode 100644
--- /dev/null
+++ b/tests/test_guarded_self_improvement.py
@@ -0,0 +1,2 @@
+def test_added_regression():
+    assert True
"""
        valid, reason, metadata = validate_patch(patch)
        self.assertTrue(valid, reason)
        self.assertEqual(set(metadata["paths"]), {
            "tools/demo.py", "tests/test_guarded_self_improvement.py"
        })
        self.assertEqual(metadata["new_test_functions"], 1)

    def test_workflow_patch_is_rejected(self):
        patch = """diff --git a/.github/workflows/unsafe.yml b/.github/workflows/unsafe.yml
index 1111111..2222222 100644
--- a/.github/workflows/unsafe.yml
+++ b/.github/workflows/unsafe.yml
@@ -1 +1,2 @@
 name: Test
+permissions: write-all
diff --git a/tests/test_guarded_self_improvement.py b/tests/test_guarded_self_improvement.py
new file mode 100644
--- /dev/null
+++ b/tests/test_guarded_self_improvement.py
@@ -0,0 +1 @@
+def test_new_regression():
"""
        valid, reason, _ = validate_patch(patch)
        self.assertFalse(valid)
        self.assertIn("protected", reason)


if __name__ == "__main__":
    unittest.main()
