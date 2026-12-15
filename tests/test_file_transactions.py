import unittest

from aria.file_transactions import (
    apply_approved_changes,
    redo_transaction,
    undo_transaction,
)


class FileTransactionTests(unittest.TestCase):
    def test_requires_explicit_approval(self):
        with self.assertRaises(PermissionError):
            apply_approved_changes(
                {"app.py": "old"},
                {"app.py": "new"},
                transaction_id="tx-1",
            )

    def test_apply_undo_and_redo(self):
        original = {"app.py": "old"}
        applied = apply_approved_changes(
            original, {"app.py": "new", "new.py": "created"},
            approved=True, transaction_id="tx-2",
        )
        self.assertEqual(applied["files"]["app.py"], "new")
        self.assertIn("new.py", applied["files"])
        self.assertFalse(applied["files_modified_on_disk"])

        undone = undo_transaction(applied["files"], applied["transaction"])
        self.assertEqual(undone["files"], original)
        self.assertEqual(undone["transaction"]["status"], "undone")

        redone = redo_transaction(undone["files"], undone["transaction"])
        self.assertEqual(redone["files"], applied["files"])
        self.assertEqual(redone["transaction"]["status"], "applied")
        self.assertEqual(
            [entry["action"] for entry in redone["transaction"]["audit"]],
            ["apply", "undo", "redo"],
        )

    def test_undo_detects_concurrent_edit(self):
        applied = apply_approved_changes(
            {"app.py": "old"}, {"app.py": "new"},
            approved=True, transaction_id="tx-3",
        )
        with self.assertRaises(RuntimeError):
            undo_transaction({"app.py": "someone else's edit"}, applied["transaction"])

    def test_redo_detects_concurrent_edit(self):
        applied = apply_approved_changes(
            {"app.py": "old"}, {"app.py": "new"},
            approved=True, transaction_id="tx-4",
        )
        undone = undo_transaction(applied["files"], applied["transaction"])
        with self.assertRaises(RuntimeError):
            redo_transaction({"app.py": "other"}, undone["transaction"])

    def test_rejects_path_traversal_and_absolute_paths(self):
        with self.assertRaises(ValueError):
            apply_approved_changes(
                {}, {"../outside.py": "bad"},
                approved=True, transaction_id="tx-5",
            )
        with self.assertRaises(ValueError):
            apply_approved_changes(
                {}, {"/outside.py": "bad"},
                approved=True, transaction_id="tx-6",
            )

    def test_no_op_is_not_undoable(self):
        result = apply_approved_changes(
            {"app.py": "same"}, {"app.py": "same"},
            approved=True, transaction_id="tx-7",
        )
        self.assertEqual(result["transaction"]["status"], "no_op")
        with self.assertRaises(ValueError):
            undo_transaction(result["files"], result["transaction"])


if __name__ == "__main__":
    unittest.main()
