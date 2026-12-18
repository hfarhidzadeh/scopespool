"""The process server rebuilds an exact n-gram embedder in each worker."""
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from dynmemory import MemoryStore
from dynmemory.auth import TokenAuthority
from dynmemory.embeddings import NGramHashEmbedder, SentenceTransformerEmbedder
from dynmemory.server import ProcessScopeSpoolServer, ScopeSpoolClient, ScopeSpoolServer

QUERIES = ['invoice', 'invoices payment', 'launch plan', 'secret budget', 'quarterly review',
           'deploy schedule', 'reciept']
PARAMS = dict(dimensions=128, n=2, min_similarity=0.1)


def _authority(root):
    return TokenAuthority(b's' * 32, revocation_path=root / 'revocations.db')


def _fixture(db, embedder):
    store = MemoryStore(db, embedder=embedder)
    store.join_channel('public', 'alice')
    store.join_channel('public', 'bob')
    store.join_channel('secret', 'bob')
    for text in ['invoice paid in March', 'invoices were sent late', 'launch plan for the product',
                 'quarterly review of invoices', 'deploy schedule moved to Friday',
                 'receipt for the payment', 'payment plan agreed']:
        store.add_memory(text, 'fact', channel='public')
    for text in ['secret budget for launch', 'secret invoice approvals']:
        store.add_memory(text, 'fact', channel='secret')
    return store


def _run(server):
    thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05}
                              if isinstance(server, ProcessScopeSpoolServer) else {})
    thread.start()
    return thread


def _stop(server, thread):
    server.shutdown()
    thread.join(timeout=15)
    server.server_close()


def _searches(sock, tokens):
    out = []
    for who, token in tokens.items():
        client = ScopeSpoolClient(sock, token, timeout=30)
        for query in QUERIES:
            out.append((who, query, client.search(query, limit=10)))
    # A joint audience passes the other members' tokens, not their IDs.
    joint = ScopeSpoolClient(sock, tokens['alice'], timeout=30)
    for query in QUERIES:
        out.append(('alice+bob', query,
                    joint.search(query, limit=10, audience=[tokens['bob']])))
    return out


class NGramProcessServerTests(unittest.TestCase):
    def collect(self, process_options=None):
        with tempfile.TemporaryDirectory(dir='/tmp', prefix='ss-ng-') as directory:
            root = Path(directory)
            authority = _authority(root)
            tokens = {name: authority.issue(name) for name in ('alice', 'bob')}
            with _fixture(root / 'store.db', NGramHashEmbedder(**PARAMS)) as store:
                results = []
                for kind in ('threaded', 'process'):
                    sock = root / kind[0]
                    if kind == 'threaded':
                        server = ScopeSpoolServer(sock, store, authority)
                    else:
                        server = ProcessScopeSpoolServer(sock, store, authority, workers=2)
                        if process_options:
                            server._options['ngram_embedder'] = process_options
                    thread = _run(server)
                    try:
                        results.append(_searches(sock, tokens))
                    finally:
                        _stop(server, thread)
                return results

    def compare(self, threaded, process):
        self.assertEqual(len(threaded), len(process))
        exact = True
        hits = 0
        for (who, query, a), (_, _, b) in zip(threaded, process):
            hits += len(a)
            self.assertEqual([r['memory']['id'] if 'memory' in r else r['id'] for r in a],
                             [r['memory']['id'] if 'memory' in r else r['id'] for r in b],
                             (who, query))
            for x, y in zip(a, b):
                self.assertAlmostEqual(x['score'], y['score'], delta=1e-9, msg=(who, query))
                exact = exact and x['score'] == y['score']
        self.assertGreater(hits, 10)
        return exact

    def test_threaded_and_process_servers_agree(self):
        exact = self.compare(*self.collect())
        print('\nngram equivalence scores exactly equal:', exact)

    def test_fault_control_different_worker_embedder_is_detected(self):
        wrong = dict(PARAMS, n=3)
        with self.assertRaises(AssertionError) as caught:
            self.compare(*self.collect(wrong))
        print('\nfault control failed as intended:', str(caught.exception)[:200])

    def test_exact_ngram_parameters_are_forwarded(self):
        with tempfile.TemporaryDirectory(dir='/tmp', prefix='ss-ng-') as directory:
            root = Path(directory)
            with MemoryStore(root / 's.db', embedder=NGramHashEmbedder(**PARAMS)) as store:
                server = ProcessScopeSpoolServer(root / 's', store, _authority(root))
                try:
                    self.assertEqual(server._options['ngram_embedder'], PARAMS)
                finally:
                    server.server_close()
            with MemoryStore(root / 'p.db') as store:
                server = ProcessScopeSpoolServer(root / 'p', store, _authority(root))
                try:
                    self.assertNotIn('ngram_embedder', server._options)
                finally:
                    server.server_close()

    def test_other_embedders_and_equivalence_are_refused(self):
        class Sub(NGramHashEmbedder):
            pass

        class Custom:
            name = 'custom'
            min_similarity = 0.1

            def __call__(self, texts):
                return [[1.0] for _ in texts]

        stand_in = SentenceTransformerEmbedder.__new__(SentenceTransformerEmbedder)
        stand_in.name, stand_in.min_similarity = 'st', 0.3
        with tempfile.TemporaryDirectory(dir='/tmp', prefix='ss-ng-') as directory:
            root = Path(directory)
            for label, embedder in (('st', stand_in), ('sub', Sub()), ('custom', Custom())):
                with self.subTest(label), MemoryStore(root / (label + '.db'), embedder=embedder) as store:
                    with self.assertRaisesRegex(ValueError, 'process workers require'):
                        ProcessScopeSpoolServer(root / label, store, _authority(root))
            with MemoryStore(root / 'c.db', claim_equivalence=lambda a, b: True) as store:
                with self.assertRaisesRegex(ValueError, 'process workers require'):
                    ProcessScopeSpoolServer(root / 'c', store, _authority(root))
            with MemoryStore(':memory:', embedder=NGramHashEmbedder()) as store:
                with self.assertRaisesRegex(ValueError, 'process workers require'):
                    ProcessScopeSpoolServer(root / 'm', store, _authority(root))


if __name__ == '__main__':
    unittest.main()
