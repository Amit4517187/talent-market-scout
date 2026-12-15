import unittest
from unittest.mock import patch
from types import SimpleNamespace
from app import start, resume, Request, build
from market import salary, board
from analysis import aggregate, extract
import httpx


class ScoutTests(unittest.TestCase):

    def test_clear_and_sparse(self):
        b = start(Request(role='Product Manager', location='San Francisco'), True)['brief']
        self.assertEqual(b['run_notes']['clarifications'], [])
        self.assertEqual(len(b['run_notes']['attempts']), 3)
        self.assertEqual(b['metrics']['total'], 11)
        self.assertEqual(b['metrics']['annual_median'], 396000)
        self.assertEqual(b['insights'][0]['confidence'], 'Low')

    def test_two_pauses(self):
        first = start(Request(role='Engineer', location='Texas', approve=True), True)
        self.assertEqual(len(first['questions']), 2)
        second = resume(first['thread'], {'role': 'Software Engineer', 'location': 'New York City'})
        self.assertEqual(first['thread'], second['thread'])
        self.assertEqual(second['kind'], 'approve')
        b = resume(second['thread'], {'target': 15})['brief']
        self.assertEqual(len(b['evidence']), 16)
        self.assertEqual(len(set((p['url'] for p in b['evidence']))), 16)
        self.assertEqual(len(b['run_notes']['attempts']), 2)

    def test_unclear(self):
        r = start(Request(role='Engineer', location='London'), True)
        for _ in range(2):
            r = resume(r['thread'], {'role': 'not sure'})
        self.assertIn('stopped', r)

    def test_empty(self):
        b = start(Request(role='Cave Cartographer', location='Mars'), True)['brief']
        self.assertIsNone(b['metrics']['annual_median'])
        self.assertIsNone(b['metrics']['disclosure_pct'])
        self.assertEqual(b['evidence'], [])

    def test_pay(self):
        pay = dict(minValue=10, maxValue=20, interval='1 HOUR', currencyCode='USD')
        self.assertEqual(salary(pay, 'USD'), 31200)
        self.assertIsNone(salary(pay, 'EUR'))
        self.assertIsNone(salary(None, 'USD'))
        self.assertIsNone(salary(dict(pay, maxValue=3), 'USD'))

    def test_batches(self):

        class Fake:
            calls = 0

            def with_structured_output(self, *args):
                return self

            def with_retry(self, **kw):
                return self

            def invoke(self, *args):
                self.calls += 1
                raise ValueError()
        fake = Fake()
        posts = aggregate(
            dict(posts=[{'text': 'Postgres PostgreSQL Postgres', 'title': 'Database Engineer'}] * 215, warnings=[]),
            fake,
        )['posts']
        self.assertEqual(fake.calls, 11)
        self.assertEqual(len(posts), 215)
        self.assertTrue(all((p['skills'] == ['PostgreSQL'] for p in posts)))

    def test_model_terms_must_be_grounded(self):

        class Fake:

            def with_structured_output(self, *args):
                return self

            def with_retry(self, **kw):
                return self

            def invoke(self, *args):
                return SimpleNamespace(rows=[SimpleNamespace(index=0, skills=['C++', 'Java', 'Python'])])
        rows = [dict(text='C++ and JavaScript', title='Developer')]
        extract(rows, Fake(), [])
        self.assertEqual(rows[0]['skills'], ['C++'])

    @patch('market.time.sleep')
    @patch('market.httpx.get')
    def test_timeout_and_limit(self, get, sleep):
        get.side_effect = httpx.ReadTimeout('timeout')
        with self.assertRaises(httpx.ReadTimeout):
            board('test', 0)
        self.assertEqual(get.call_count, 2)
        get.side_effect = None
        get.return_value = httpx.Response(429, request=httpx.Request('GET', 'https://example.org'))
        with self.assertRaises(httpx.HTTPStatusError):
            board('test', 1)
        self.assertEqual(get.call_count, 3)

    @unittest.skipUnless(build, 'Graph packages required')
    def test_live_tool_with_mocked_http(self):
        from market import snapshot
        from nodes import intake
        state = intake(Request(role="Software Engineer", location="New York City"), None)
        state["today"] = "2026-12-15"
        with patch.dict("os.environ", {"BOARDS":"openai,ramp,elevenlabs"}), patch(
            "market.board", side_effect=lambda name, bucket: snapshot()[name]
        ):
            config = {"configurable": {"thread_id": "test-tool"}}
            b = build().invoke(state, config)["brief"]
            self.assertEqual(len(b["evidence"]), 16)

    def test_model_tool_decisions_and_fallback(self):
        from nodes import intake, plan_search, fetch
        from unittest.mock import MagicMock
        state = intake(Request(role='Software Engineer', location='New York City'), None)
        state.update(plan_search(state, None))
        fake = MagicMock()
        call = {'name': 'fetch_postings', 'args': {'titles': ['Software Engineer'], 'days': 35}}
        fake.bind_tools.return_value.invoke.return_value.tool_calls = [call]
        with patch('nodes.job_tool') as create:
            tool = create.return_value
            tool.name = 'fetch_postings'
            tool.invoke.return_value = dict(boards=['mock'], warnings=[], posts=[])
            state.update(fetch(state, fake))
            tool.invoke.assert_called_once_with(call['args'])
            self.assertEqual(state['attempts'][0]['selection'], 'model')
            call['args']['days'] = 10000
            state.update(fetch(state, fake))
            self.assertEqual(state['attempts'][1]['selection'], 'rules')
            self.assertEqual(state['attempts'][1]['days'], 90)
            self.assertTrue(any('Tool selection' in w for w in state['warnings']))

    def test_cannot_mix_salary_currencies(self):
        b = start(Request(role='Software Engineer', location='New York City', currency='EUR'), True)['brief']
        self.assertEqual(b['metrics']['disclosed'], 16)
        self.assertEqual(b['metrics']['comparable'], 0)
        self.assertIsNone(b['metrics']['annual_median'])
