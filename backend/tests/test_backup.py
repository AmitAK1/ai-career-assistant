import pytest

from app import auth, backup


def test_restore_brings_back_the_old_data_and_can_be_undone():
    auth.create_user("asha", "password1")
    saved = backup.create()
    auth.create_user("bala", "password1")
    backup.restore(str(saved))
    assert auth.log_in("asha", "password1") and not auth.log_in("bala", "password1")
    newest = sorted(saved.parent.glob("app-*.db"))[-1]
    backup.restore(str(newest))
    assert auth.log_in("bala", "password1")


def test_only_the_newest_backups_are_kept():
    files = [backup.create() for _ in range(backup.KEEP + 2)]
    assert sorted(files[0].parent.glob("app-*.db")) == files[2:]


def test_missing_file_changes_nothing():
    auth.create_user("asha", "password1")
    with pytest.raises(FileNotFoundError):
        backup.restore("nope.db")
    assert auth.log_in("asha", "password1")
