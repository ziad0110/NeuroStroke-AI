import pytest

from app.backup import create_backup, restore_to_new_directory, verify_backup


def test_consistent_local_backup_and_restore_drill_preserve_artifacts(signed, tmp_path):
    backup = create_backup(tmp_path / "backup")
    result = verify_backup(backup)
    assert result["verified"] and result["artifacts"] >= 4
    restored = tmp_path / "restored"
    assert restore_to_new_directory(backup, restored)["database_integrity"] == "ok"
    assert verify_backup(restored) == result
    assert not (backup / ".env").exists()
    with pytest.raises(FileExistsError):
        restore_to_new_directory(backup, restored)
    artifact = next((restored / "assets").rglob("*.nii.gz"))
    artifact.write_bytes(b"tampered restore fixture")
    with pytest.raises(ValueError, match="checksum"):
        verify_backup(restored)
    assert verify_backup(backup)["verified"]
