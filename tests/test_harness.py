def test_repo_root_is_importable():
    import config
    assert config.APP_NAME == "Daily Activity Tracker"
