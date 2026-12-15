"""Graph, market adapter and API regression checks with controlled inputs."""
from datetime import date
from threading import Event
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx
from langgraph.types import Command

import adzuna
from agent import build
from app import app
from market import salary
from models import Plan, Request
from nodes import intake


class Verification(unittest.TestCase):
    def test_parallel_sizes_and_merge_survive_worker_delay(self):
        graph = build()
        for count in (201, 215, 500, 1000):
            event = Event()
            sample = [
                dict(id=str(i), title='Data Analyst', employer='Test', location='London',
                     date=date.today().isoformat(), url=f'https://example.org/{i}',
                     pay=None, annual=None, text='Postgres PostgreSQL K8s JS Golang ML')
                for i in range(count)
            ]
            from analysis import analyse_batch

            def stagger(task, model):
                result = analyse_batch(task, model)
                if task['offset'] == 0 and not event.wait(5):
                    self.fail('Another batch did not execute concurrently')
                if task['offset']:
                    event.set()
                return result

            with self.subTest(count=count), patch('agent.analyse_batch', side_effect=stagger), patch(
                'nodes.job_tool'
            ) as tool:
                tool.return_value.invoke.return_value = dict(posts=sample, warnings=[], boards=['fixture'])
                result = graph.invoke(intake(Request(role='Data Analyst', location='London'), None),
                                      {'configurable': {'thread_id': str(count)}, 'max_concurrency': 4})
                brief = result['brief']
                self.assertEqual([p['id'] for p in brief['evidence']], [str(i) for i in range(count)])
                for skill in ('PostgreSQL', 'Kubernetes', 'JavaScript', 'Go', 'Machine learning'):
                    self.assertEqual(brief['metrics']['skills'][skill], count)

    def test_checkpoint_isolation_and_edited_plan(self):
        graph = build()
        a = {'configurable': {'thread_id': 'a'}}
        b = {'configurable': {'thread_id': 'b'}}
        for config in (a, b):
            state = intake(Request(role='Engineer', location='Texas', approve=True), None, True)
            self.assertEqual(graph.invoke(state, config)['__interrupt__'][0].value['kind'], 'clarify')
        paused = graph.invoke(Command(resume={'role': 'Software Engineer', 'location': 'Austin'}), a)
        self.assertEqual(paused['__interrupt__'][0].value['kind'], 'approve')
        result = graph.invoke(Command(resume={'titles': ['Cave Cartographer'], 'days': 7, 'target': 2}), a)
        self.assertEqual(len(result['attempts']), 3)
        self.assertEqual([row['days'] for row in result['attempts']], [7, 14, 28])
        self.assertEqual(result['posts'], [])
        self.assertEqual(graph.get_state(b).values['qa'], [])

    def test_adzuna_pagination_salary_and_ashby_fallback(self):
        from market import job_tool
        job = dict(id='1', company=dict(display_name='Example'), title='Data Analyst',
                   location=dict(display_name='Bengaluru', area=['India', 'Karnataka', 'Bengaluru']),
                   created='2026-12-12T12:00:00Z', redirect_url='https://example.org/1?reference=a',
                   salary_min=800000, salary_max=1000000, salary_is_predicted='0', description='SQL')
        request = Request(role='Data Analyst', location='Bangalore', currency='INR')
        plan = Plan(titles=['Data Analyst'], location='Bangalore', days=45, target=10)
        with patch('adzuna.PAGE_SIZE', 2), patch.dict(
            'os.environ', {'BOARDS': 'ramp', 'JOBS_PROVIDER': 'auto',
                           'ADZUNA_APP_ID': 'fake', 'ADZUNA_APP_KEY': 'fake'}
        ), patch('market.board', return_value=[]), patch('adzuna.get_page', side_effect=[
            dict(count=3, results=[job, dict(job, id='2', salary_is_predicted='1',
                                            redirect_url='https://example.org/2')]),
            dict(count=3, results=[dict(job, id='3', redirect_url='https://example.org/3')]),
        ]) as get:
            result = job_tool(request, plan, '2026-12-15').invoke(dict(titles=plan.titles, days=45))
        self.assertEqual([(args[0], args[1]) for args, _ in get.call_args_list], [('in', 1), ('in', 2)])
        self.assertEqual(result['warnings'], [])
        self.assertEqual(result['boards'], ['ramp', 'Adzuna'])
        self.assertEqual([r['annual'] for r in result['posts']], [900000, None, 900000])
        self.assertEqual(result['posts'][0]['url'], job['redirect_url'])

        response = httpx.Response(429, request=httpx.Request('GET', 'https://example.org'))
        with patch('adzuna.get_page', side_effect=httpx.HTTPStatusError('throttled', request=response.request,
                                                                       response=response)):
            rows, warnings = adzuna.search(request, plan.titles, 45, '2026-12-15', ('fake', 'fake'))
        self.assertEqual(rows, [])
        self.assertEqual(warnings, ['Adzuna: HTTP 429'])

    def test_salary_periods_and_currency_guard(self):
        for period, factor, currency in (
            ('1 MONTH', 12, 'INR'), ('1 WEEK', 52, 'GBP'), ('1 YEAR', 1, 'EUR')
        ):
            pay = dict(minValue=1000, maxValue=2000, currencyCode=currency, interval=period)
            self.assertEqual(salary(pay, currency), 1500 * factor)
            self.assertIsNone(salary(pay, 'USD'))
            self.assertIsNone(salary(dict(pay, interval=None), currency))

    def test_live_without_model_is_rejected_and_replay_is_accessible(self):
        with patch('app.model', None), patch.dict('os.environ', {'SCOUT_DEMO_PASSWORD': 'demo-value'}):
            client = TestClient(app)
            self.assertEqual(client.get('/').status_code, 401)
            client.auth = ('scout', 'demo-value')
            request = dict(role='Product Manager', location='San Francisco')
            self.assertEqual(client.post('/start', json=request).status_code, 503)
            payload = client.post('/start?replay=true', json=request).json()
            self.assertEqual(payload['brief']['metrics']['total'], 11)
            self.assertIn('## Source postings', payload['markdown'])
