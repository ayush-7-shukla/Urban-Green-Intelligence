from functools import lru_cache


def bounded_cache(maxsize=3):
    return lru_cache(maxsize=maxsize)
