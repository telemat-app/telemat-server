"""Threads for the modules' slow calls to other services, apart from the ones Synapse answers with.

Synapse encodes its replies on the reactor's pool of ten threads, which is also what ModuleApi.defer_to_thread uses. A
bridge checks the user's token with Synapse before it answers, so ten calls to bridges at once used to wait for replies
that no thread was left to encode, and the whole server stood still until they timed out. Every module that waits for
another service therefore runs the call here. Used by the modules next to it; not a module of its own.
"""
from functools import partial
from threading import Thread

from synapse.logging.context import defer_to_threadpool
from synapse.module_api import ModuleApi
from twisted.python.threadpool import ThreadPool

# A login step that waits for the phone holds its thread for minutes.
MAX_THREADS = 40

_pools: dict[str, ThreadPool] = {}


async def run_apart(api: ModuleApi, name: str, f, *args):
    """Runs a slow function on the threads of that name. More calls than threads wait for each other, nothing else."""
    pool = _pools.get(name)
    if pool is None:
        pool = _pools[name] = ThreadPool(minthreads=0, maxthreads=MAX_THREADS, name=name)
        # Synapse doesn't wait for them when it stops.
        pool.threadFactory = partial(Thread, daemon=True)
        pool.start()
    return await defer_to_threadpool(api._hs.get_reactor(), pool, f, *args)
