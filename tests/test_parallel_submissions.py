"""Parallel human submissions to a real loopback server with model dispatch disabled."""
import asyncio
import uuid

from test_config_server import bootstrap, serving
from workbench.server import APP_KEY


async def test_two_teams_can_submit_identical_text_without_crossing_or_repeating(tmp_path):
    async with serving(tmp_path) as (auth, app, client):
        await bootstrap(auth, client)
        engine = app[APP_KEY]
        engine.kick = lambda agent: None
        engine.settings.value['providers'][0]['model'] = 'fixture'
        common = {'Origin': auth.origin, 'X-Workbench-Instance': engine.instance_id}

        async def repeat(path, body):
            operation = str(uuid.uuid4())
            headers = {**common, 'X-Workbench-Operation': operation}

            async def send():
                async with client.post(auth.origin + path, headers=headers, json=body) as response:
                    value = await response.json()
                    assert ((response.status == 200 and value['ok'] is True)
                            or (response.status == 409 and value['code'] == 'operation_pending'))
                    return response.status

            statuses = await asyncio.gather(*(send() for _ in range(12)))
            assert 200 in statuses
            async with client.get(auth.origin + '/api/operations/' + operation, headers=common) as response:
                record = await response.json()
                assert record['status'] == 'accepted' and record['operation_id'] == operation
                return record['run_id']

        task = {'task': 'parallel test fixture', 'pm_profile': 'local', 'max_workers': 0, 'worker_profiles': []}
        runs = await asyncio.gather(repeat('/api/runs', task), repeat('/api/runs', task))
        assert len(set(runs)) == 2 and set(engine.runs) == set(runs)
        agents = [engine.agents[engine.runs[r]['pm_agent_ids'][0]] for r in runs]
        revisions = [a.result_revision for a in agents]
        results = await asyncio.gather(*(repeat('/api/agents/' + a.id + '/message', {'text': 'same text'})
                                         for a in agents))
        assert runs == results
        for agent, revision in zip(agents, revisions):
            assert agent.result_revision == revision + 1
            assert sum(1 for text, human in agent.pending if human and text == 'same text') == 1
