from aria.auth.oidc_transactions import SQLiteOIDCTransactionStore


def test_oidc_transaction_is_bound_and_consumed_once(tmp_path):
    store = SQLiteOIDCTransactionStore(tmp_path / "oidc.sqlite3")
    binding = "b" * 48
    started = store.create(binding, now=1000)

    assert started.state
    assert started.nonce
    assert started.code_verifier
    assert started.code_challenge
    assert store.consume(started.state, "x" * 48, now=1001) is None

    consumed = store.consume(started.state, binding, now=1001)
    assert consumed is not None
    assert consumed.nonce == started.nonce
    assert consumed.code_verifier == started.code_verifier
    assert consumed.expires_at == 1600
    assert store.consume(started.state, binding, now=1002) is None


def test_expired_oidc_transaction_cannot_be_consumed(tmp_path):
    store = SQLiteOIDCTransactionStore(tmp_path / "oidc.sqlite3")
    binding = "b" * 48
    started = store.create(binding, ttl_seconds=60, now=1000)

    assert store.consume(started.state, binding, now=1060) is None


def test_oidc_transaction_rejects_bad_inputs(tmp_path):
    store = SQLiteOIDCTransactionStore(tmp_path / "oidc.sqlite3")
    for binding in ("short", "", None):
        try:
            store.create(binding)
        except ValueError:
            pass
        else:
            raise AssertionError("weak browser binding should be rejected")

    for ttl in (0, 59, 901, True, 120.5):
        try:
            store.create("b" * 48, ttl_seconds=ttl)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid transaction TTL should be rejected")
