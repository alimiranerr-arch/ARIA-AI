import unittest

from aria.sandbox import SandboxError, SandboxPolicy, SandboxedCodeExecutor


def safe_result(**overrides):
    result = {
        "exit_code": 0, "stdout": "ok", "stderr": "", "timed_out": False,
        "resource_limited": False, "network_disabled": True, "non_root": True,
        "read_only_base": True, "ephemeral_workspace": True,
        "host_secrets_mounted": False,
    }
    result.update(overrides)
    return result


class FakeSandbox:
    def __init__(self, result=None):
        self.result = result or safe_result()
        self.calls = 0

    def execute(self, *, source, policy):
        self.calls += 1
        return self.result


class SandboxContractTests(unittest.TestCase):
    def test_valid_attested_backend_result_is_returned(self):
        executor = SandboxedCodeExecutor(FakeSandbox())
        result = executor.run(source="print('ok')", policy=SandboxPolicy("Python"))
        self.assertTrue(result.backend_attested)
        self.assertEqual(result.exit_code, 0)

    def test_network_enabled_policy_is_rejected_before_backend(self):
        backend = FakeSandbox()
        executor = SandboxedCodeExecutor(backend)
        with self.assertRaises(SandboxError):
            executor.run(source="print('x')", policy=SandboxPolicy("Python", network_enabled=True))
        self.assertEqual(backend.calls, 0)

    def test_host_secret_mount_policy_is_rejected(self):
        with self.assertRaises(SandboxError):
            SandboxPolicy("Python", host_secrets_mounted=True).validate()

    def test_backend_without_attestation_fails_closed(self):
        backend = FakeSandbox({"exit_code": 0, "stdout": "", "stderr": ""})
        with self.assertRaises(SandboxError):
            SandboxedCodeExecutor(backend).run(
                source="print('x')", policy=SandboxPolicy("Python")
            )

    def test_backend_claiming_network_access_is_rejected(self):
        backend = FakeSandbox(safe_result(network_disabled=False))
        with self.assertRaises(SandboxError):
            SandboxedCodeExecutor(backend).run(
                source="print('x')", policy=SandboxPolicy("Python")
            )

    def test_unknown_language_has_no_execution_profile(self):
        with self.assertRaises(SandboxError):
            SandboxPolicy("Rust").validate()

    def test_source_size_is_bounded(self):
        with self.assertRaises(SandboxError):
            SandboxedCodeExecutor(FakeSandbox()).run(
                source="x" * 100_001, policy=SandboxPolicy("Python")
            )

    def test_output_limit_is_enforced(self):
        backend = FakeSandbox(safe_result(stdout="x" * 1025))
        with self.assertRaises(SandboxError):
            SandboxedCodeExecutor(backend).run(
                source="print('x')",
                policy=SandboxPolicy("Python", output_limit_bytes=1024),
            )


if __name__ == "__main__":
    unittest.main()
