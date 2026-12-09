from aria.auth.session_store import SQLiteSessionStore


def test_session_is_stored_as_digest_and_can_be_loaded(tmp_path):
    database = tmp_path / "sessions.sqlite3"
    store = SQLiteSessionStore(database)

    token = store.create_session("internal-user-1", ttl_seconds=120, now=1000)
    session = store.get_session(token, now=1001)

    assert session is not None
    assert session.user_id == "internal-user-1"
    assert session.created_at == 1000
    assert session.expires_at == 1120


def test_expired_and_unknown_sessions_are_not_returned(tmp_path):
    store = SQLiteSessionStore(tmp_path / "sessions.sqlite3")
    token = store.create_session("user-1", ttl_seconds=60, now=100)

    assert store.get_session(token, now=159) is not None
    assert store.get_session(token, now=160) is None
    assert store.get_session("unknown-token", now=101) is None


def test_revocation_blocks_session(tmp_path):
    store = SQLiteSessionStore(tmp_path / "sessions.sqlite3")
    token = store.create_session("user-1", now=100)

    assert store.revoke_session(token, now=101)
    assert store.get_session(token, now=102) is None
    assert not store.revoke_session(token, now=103)


def test_revoke_all_for_user_does_not_touch_other_users(tmp_path):
    store = SQLiteSessionStore(tmp_path / "sessions.sqlite3")
    first = store.create_session("user-1", now=100)
    second = store.create_session("user-1", now=100)
    other = store.create_session("user-2", now=100)

    assert store.revoke_all_for_user("user-1", now=101) == 2
    assert store.get_session(first, now=102) is None
    assert store.get_session(second, now=102) is None
    assert store.get_session(other, now=102) is not None


def test_invalid_session_options_are_rejected(tmp_path):
    store = SQLiteSessionStore(tmp_path / "sessions.sqlite3")

    for bad_user in ("", " ", None, "x" * 257):
        try:
            store.create_session(bad_user)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid user id should be rejected")

    for bad_ttl in (0, -1, True, 60.5, 60 * 60 * 24 * 31):
        try:
            store.create_session("user-1", ttl_seconds=bad_ttl)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid TTL should be rejected")
