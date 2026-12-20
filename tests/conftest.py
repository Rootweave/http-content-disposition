from hypothesis import settings

# CI runners vary a lot in speed; a per-example deadline only causes flakes.
settings.register_profile("default", deadline=None)
settings.load_profile("default")
