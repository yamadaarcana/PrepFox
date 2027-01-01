"""Exercise real Git commits and restores in private temporary directories, never on GitHub."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import backup
from store import Store


class BackupTest(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = tmp / "original"
        self.fresh = tmp / "recovered"
        self.remote = tmp / "remote.git"
        subprocess.run(["git", "init", "--bare", "-q", str(self.remote)], check=True)
        self.enterContext(patch.object(backup, "REMOTE", str(self.remote)))
        self.enterContext(patch.object(backup, "PROTOCOL", "file"))
        self.info = dict(id=backup.REPO_ID, full_name=backup.REPO, private=True,
                         visibility="private", permissions={"push": True})
        run = backup.command

        def transport(args, **kwargs):
            if args[0] == "gh":
                self.assertEqual(args, ["gh", "api", "--hostname", "github.com", "repos/" + backup.REPO])
                return json.dumps(self.info).encode()
            return run(args, **kwargs)

        self.enterContext(patch.object(backup, "command", side_effect=transport))
        self.aws = Store(self.root / "study.json")

    def git(self, *args):
        return subprocess.check_output(["git", "--git-dir", str(self.remote), *args]).decode().strip()

    def test_round_trip_both_exams_no_credentials_or_logs(self):
        eiken = Store(self.root / "eiken-grade1.json", exam="eiken")
        sample = eiken.questions("eiken1.reading.sentence")[0]
        eiken.bookmark(sample["id"], True)
        aid = eiken.add_attempt(sample["id"], "3", dict(score=1, choices=[3], max_score=1,
                                study_prompt="Give an example"), "Local", "Answer key")
        eiken.save_study_response(sample["id"], aid, "Example reply", "ChatGPT", "mock")
        ident = self.aws.add_question("1.1.1", "Generated question", "Key", "ChatGPT", "model")
        self.aws.save_settings({"difficulty": "hard"})
        self.aws.add_attempt(ident, "Detailed answer", {"score": 74, "feedback": "Review"}, "ChatGPT", "model")
        with self.aws.transaction() as obj:
            obj["settings"]["nano_key"] = "NEVER-EXPORT"
            obj["session"] = {"credentials": "NEVER-EXPORT"}
        for name in ("ai.jsonl", "eiken-grade1-ai.jsonl", ".env", "notes.txt"):
            (self.root / name).write_text("NEVER-EXPORT")
        self.assertIn("Backed up", backup.execute("enable", self.root))
        self.assertEqual(self.git("branch", "--format=%(refname)"), backup.REF)
        self.assertEqual(set(self.git("ls-tree", "--name-only", "backups").splitlines()), set(backup.FILES))
        self.assertNotIn("NEVER-EXPORT", self.git("show", "backups:study.json"))
        self.assertIn("Verified", backup.execute("now", self.root))
        self.assertEqual(self.git("rev-list", "--count", "backups"), "1")
        self.aws.bookmark(ident, True)
        backup.execute("auto", self.root)
        self.assertEqual(self.git("rev-list", "--count", "backups"), "2")
        self.assertIn("Restored", backup.execute("restore", self.fresh))
        self.assertEqual(backup.snapshot(self.fresh), backup.snapshot(self.root))
        self.assertEqual(Store(self.fresh / "study.json").settings()["difficulty"], "hard")
        self.assertTrue(Store(self.fresh / "study.json").get_question(ident)["bookmarked"])
        self.assertEqual(Store(self.fresh / "eiken-grade1.json", exam="eiken").attempts(sample["id"])[0]
                         ["evaluation"]["study_response"], "Example reply")
        self.assertTrue(all((self.fresh / name).stat().st_mode & 0o777 == 0o600 for name in backup.FILES))
        backup.execute("now", self.fresh)
        self.assertEqual(self.git("rev-list", "--count", "backups"), "2")

    def test_public_wrong_id_and_read_only_repository_are_refused(self):
        for change in ({"private": False}, {"visibility": "public"}, {"id": -1},
                       {"full_name": "another/repo"}, {"archived": True}, {"permissions": {}}):
            with self.subTest(change=change), patch.dict(self.info, change):
                with self.assertRaises(backup.BackupError):
                    backup.execute("enable", self.root)
        self.assertFalse(self.git("branch"))
        self.assertIn("Last check failed", backup.status(self.root))

    def test_secret_corrupt_and_missing_sources_leave_last_good_head(self):
        backup.execute("enable", self.root)
        head = self.git("rev-parse", "backups")
        original = self.aws.path.read_bytes()
        with patch.dict(os.environ, {"NANOGPT_API_KEY": "demo-not-a-real-key"}):
            self.aws.add_attempt("sample-0012", "demo-not-a-real-key", {"score": 5}, "test", "test")
            with self.assertRaisesRegex(backup.BackupError, "credential"):
                backup.execute("auto", self.root)
            self.assertNotIn("demo-not-a-real-key", backup.status(self.root))
        self.aws.path.write_text("{")
        with self.assertRaises(backup.BackupError):
            backup.execute("auto", self.root)
        self.aws.path.unlink()
        with self.assertRaises(backup.BackupError):
            backup.execute("auto", self.root)
        (self.root / "bad").write_bytes(original)
        self.aws.path.symlink_to("bad")
        with self.assertRaises(backup.BackupError):
            backup.execute("auto", self.root)
        self.assertEqual(head, self.git("rev-parse", "backups"))

    def test_existing_local_and_newer_remote_are_never_overwritten(self):
        self.aws.bookmark("sample-0012", True)
        backup.execute("enable", self.root)
        backup.execute("restore", self.fresh)
        self.aws.bookmark("sample-0013", True)
        backup.execute("now", self.root)
        previous = backup.snapshot(self.fresh)
        current = self.git("rev-parse", "backups")
        with self.assertRaisesRegex(backup.BackupError, "empty practice"):
            backup.execute("restore", self.fresh)
        with self.assertRaisesRegex(backup.BackupError, "different histories"):
            backup.execute("auto", self.fresh)
        fresh_install = self.fresh / "new"
        Store(fresh_install / "study.json")
        with self.assertRaisesRegex(backup.BackupError, "different histories"):
            backup.execute("enable", fresh_install)
        self.assertEqual(previous, backup.snapshot(self.fresh))
        self.assertEqual(current, self.git("rev-parse", "backups"))

    def test_lost_confirmation_recovers_without_duplicate_commit(self):
        read_head = backup.SnapshotRepo.head
        calls = []

        def flaky(repo):
            calls.append(1)
            if len(calls) == 2:
                raise backup.BackupError("Disconnected")
            return read_head(repo)

        with patch.object(backup.SnapshotRepo, "head", flaky), self.assertRaises(backup.BackupError):
            backup.execute("enable", self.root)
        backup.execute("enable", self.root)
        self.assertEqual(self.git("rev-list", "--count", "backups"), "1")
        self.assertIn("Last verified", backup.status(self.root))

    def test_more_answers_after_interrupted_push_are_saved_next_time(self):
        backup.execute("enable", self.root)
        push = backup.SnapshotRepo.push

        def lose_confirmation(repo, commit):
            push(repo, commit)
            raise backup.BackupError("Connection lost before recording success")

        self.aws.bookmark("sample-0012", True)
        with patch.object(backup.SnapshotRepo, "push", lose_confirmation), self.assertRaises(backup.BackupError):
            backup.execute("auto", self.root)
        self.aws.add_attempt("sample-0012", "New answer", {"score": 43}, "ChatGPT", "test")
        backup.execute("auto", self.root)
        backup.execute("restore", self.fresh)
        self.assertEqual(backup.snapshot(self.fresh), backup.snapshot(self.root))
        self.assertNotIn("pending", backup.read_state(self.root))
        self.assertEqual(self.git("rev-list", "--count", "backups"), "3")

    def test_privacy_change_before_push_blocks_transfer(self):
        commit = backup.SnapshotRepo.commit

        def change_visibility(repo, tree, head):
            self.info["private"] = False
            return commit(repo, tree, head)

        with patch.object(backup.SnapshotRepo, "commit", change_visibility), self.assertRaises(backup.BackupError):
            backup.execute("enable", self.root)
        self.assertFalse(self.git("branch"))

    def test_opt_in_locking_disable_and_first_file(self):
        with patch.object(backup, "verify_repo") as check:
            self.assertEqual(backup.execute("auto", self.root), "")
            check.assert_not_called()
        self.assertIn("Waiting", backup.execute("enable", self.fresh))
        self.assertFalse(self.git("branch"))
        Store(self.fresh / "study.json")
        backup.execute("auto", self.fresh)
        with backup.lock(self.fresh / ".backup/watch.lock"):
            self.assertIn("every 5 minutes", backup.status(self.fresh))
            with self.assertRaises(backup.BackupError):
                backup.execute("restore", self.fresh)
        with backup.lock(self.fresh / ".backup/sync.lock"):
            with self.assertRaises(backup.BackupError):
                backup.execute("now", self.fresh)
        backup.execute("disable", self.fresh)
        with patch.object(backup, "verify_repo") as check:
            self.assertEqual(backup.execute("auto", self.fresh), "")
            check.assert_not_called()

    def test_worker_retries_and_makes_final_check(self):
        with patch("backup.Event") as event, patch("backup.signal.signal"), \
                patch("backup.execute", side_effect=[backup.BackupError("offline"), "", ""]) as run, \
                patch("builtins.print"):
            event.return_value.is_set.side_effect = [False, False, True]
            backup.watch(self.root)
        self.assertEqual(run.call_count, 3)
        self.assertEqual(event.return_value.wait.call_count, 2)
        event.return_value.wait.assert_called_with(300)
