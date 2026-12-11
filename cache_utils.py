"""Small bounded caches scoped to a document/model, never to all instances."""
from functools import lru_cache, update_wrapper


class instance_lru_cache:
    """Apply functools.lru_cache to each instance rather than globally.

    Decorating an instance method with lru_cache directly retains old model
    objects in the shared cache key. With one model per level/revision, that
    would keep discarded ROMs alive and gradually consume memory during edits.
    Per-instance caches are collected with their owning model instead.
    """
    def __init__(self,maxsize):
        self.maxsize=maxsize

    def __call__(self,func):
        self.func=func
        update_wrapper(self,func)
        return self

    def __get__(self,instance,owner):
        if instance is None:return self
        wrapped=lru_cache(maxsize=self.maxsize)(self.func.__get__(instance,owner))
        setattr(instance,self.func.__name__,wrapped)
        return wrapped
