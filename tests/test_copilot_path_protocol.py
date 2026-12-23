"""Managed text replies are diagnosed before any operation can escape the batch."""
import copy
import json

import pytest

from workbench import copilot_protocol as protocol
from workbench.providers import ModelReply, ProviderError


TOOLS = [{'name': name} for name in ('web_search', 'list_directory', 'write_text',
                                    'python_execute', 'reserve_paths', 'submit_candidate')]
WEB = {'tool': 'web_search', 'args': {'query': 'weather private query'}}


def envelope(*items):
    return json.dumps({'awb_protocol': protocol.PROTOCOL, 'kind': 'requests', 'requests': items},
                      ensure_ascii=False, indent=2)


def listing(path):
    return {'tool': 'list_directory', 'args': {'path': path}}


def reply(content):
    return ModelReply(text=content, raw={'provider': 'local', 'message': {'role': 'assistant', 'content': content}})


def rejected(content, reason, correctable=False, *, tools=TOOLS):
    original = reply(content)
    before = copy.deepcopy(original)
    with pytest.raises(ProviderError) as caught:
        protocol.normalize_reply(original, tools, finish_reason='stop')
    assert original == before
    error = caught.value
    assert error.copilot_reason == reason and error.copilot_correctable is correctable
    assert not error.retryable and not error.code
    assert '実行していません' in str(error)
    assert 'private' not in str(error)
    return str(error)


@pytest.mark.parametrize('raw_path', [r'C:\Project-agent', r'C:\users\private', r'D:\u12xx'])
def test_bad_backslash_with_valid_web_request_reports_only_position_and_safe_hint(raw_path, monkeypatch):
    source = envelope(WEB, listing('placeholder')).replace('placeholder', raw_path)
    with pytest.raises(json.JSONDecodeError) as caught:
        json.loads(source)
    monkeypatch.setattr(protocol.uuid, 'uuid4', lambda: pytest.fail('a partial batch was assigned a call ID'))
    message = rejected(source, 'invalid_json', True)
    assert f'{caught.value.lineno} 行 {caught.value.colno} 列' in message
    assert 'バックスラッシュ' in message and 'C:/Project-agent' in message and r'C:\\Project-agent' in message


@pytest.mark.parametrize('raw', [r'C:\temp', r'C:\new', r'C:\folder', r'C:\back', r'C:\readme', r'C:\u0000file'])
def test_valid_json_that_silently_changes_windows_path_cannot_execute(raw):
    source = envelope(WEB, listing('placeholder')).replace('placeholder', raw)
    assert json.loads(source)['requests'][1]['args']['path'] != raw
    message = rejected(source, 'invalid_path', True)
    assert '2 件目' in message and '制御文字' in message


@pytest.mark.parametrize('tool,args', [
    ('python_execute', {'inputs': [{'name': 'x', 'path': 'C:\temp'}], 'code': 'a\nb'}),
    ('reserve_paths', {'paths': ['ok', 'C:\new']}),
    ('submit_candidate', {'artifact_paths': ['private\nfile']}),
])
def test_nested_and_array_paths_are_also_checked(tool, args):
    rejected(envelope({'tool': tool, 'args': args}), 'invalid_path', True)


@pytest.mark.parametrize('path', ['C:/Project-agent', r'C:\Project-agent', r'C:\temp\new.txt',
                                  r'\\server\share\folder', '資料/メモ.txt'])
def test_valid_paths_and_multiline_text_survive_round_trip_verbatim(path):
    args = {'path': path, 'text': 'heading\nrow\tvalue\r\n', 'expected_sha256': 'missing'}
    source = envelope({'tool': 'write_text', 'args': args})
    answer = protocol.normalize_reply(reply(source), TOOLS, finish_reason='stop')
    assert answer.tool_calls[0]['arguments'] == args
    assert answer.raw['message']['content'] == source
    assert answer.raw['copilot_protocol'] == protocol.RAW_MARKER
    message = {'role': 'assistant', 'content': '', 'tool_calls': answer.tool_calls, 'provider_raw': answer.raw}
    result = {'role': 'tool', 'tool_call_id': answer.tool_calls[0]['id'], 'content': 'actual result'}
    parts = protocol.request_parts([message, result], TOOLS, 'policy')
    assert json.loads(parts['messages'][1]['content'])['requests'][0]['args'] == args


def test_missing_permission_is_distinct_and_takes_precedence_over_decoded_path_errors():
    message = rejected(envelope(WEB, listing('C:\temp')), 'tool_not_allowed', tools=[TOOLS[0]])
    assert '2 件目' in message and '許可されていません' in message
    rejected(envelope(listing('C:\new'), {'tool': 'private untrusted tool', 'args': {}}), 'tool_not_allowed')
    rejected(envelope(listing('C:\new'), {'tool': 'web_search', 'args': []}), 'invalid_protocol')


def test_saved_history_failure_is_not_a_model_correction_request():
    source = envelope(listing('C:\temp'))
    message = {'role': 'assistant', 'content': '',
               'tool_calls': [{'id': 'saved', 'name': 'list_directory', 'arguments': {'path': 'C:\temp'}}],
               'provider_raw': {**reply(source).raw, 'copilot_protocol': protocol.RAW_MARKER}}
    with pytest.raises(ProviderError) as caught:
        protocol.request_parts([message], TOOLS, 'policy')
    assert not getattr(caught.value, 'copilot_correctable', False)
    assert not getattr(caught.value, 'copilot_reason', None)


def test_correctable_syntax_is_limited_to_string_mistakes_in_complete_request_form():
    source = envelope(WEB, listing('placeholder')).replace('placeholder', r'C:\Project-agent')
    rejected('untrusted private prose\n' + source, 'invalid_json')
    rejected(source + '\nprivate', 'invalid_json')
    rejected(source.rstrip()[:-1], 'invalid_json')
    rejected(source.replace(protocol.PROTOCOL, 'private-version'), 'invalid_json')
    rejected(envelope(WEB).replace('weather private query', 'line\nbreak'), 'invalid_json', True)
    rejected(envelope(WEB).replace('"query"', '"query":"first","query"'), 'invalid_json')
    rejected(envelope(WEB).replace('"weather private query"', 'NaN'), 'invalid_json')
    rejected(envelope(WEB).replace(protocol.PROTOCOL, 'private-version'), 'invalid_protocol')


@pytest.mark.parametrize('fault', ['forbidden', 'malformed', 'duplicate', 'concatenated', 'bad_key',
                                   'overflow', 'surrogate', 'too_many', 'mixed_path'])
def test_string_error_does_not_invite_correction_for_an_unsafe_batch(fault, monkeypatch):
    first = listing('placeholder')
    source = {
        'forbidden': envelope(first, {'tool': 'private_tool', 'args': {}}),
        'malformed': envelope(first, {}),
        'duplicate': envelope(first, WEB).replace('"query"', '"query":"first","query"'),
        'concatenated': envelope(first) + envelope(WEB),
        'bad_key': envelope(first, WEB).replace('"query"', r'"q\Private"'),
        'overflow': envelope(first, WEB).replace('"weather private query"', '1e9999'),
        'surrogate': envelope(first, WEB).replace('weather private query', r'\ud800'),
        'too_many': envelope(first, *([WEB] * protocol.MAX_REQUESTS)),
        'mixed_path': envelope(first, listing('C:\temp')),
    }[fault].replace('placeholder', r'C:\Project-agent')
    monkeypatch.setattr(protocol.uuid, 'uuid4', lambda: pytest.fail('a diagnostic probe was assigned a call ID'))
    rejected(source, 'invalid_json')


def test_diagnostic_probe_handles_escaped_quotes_backslashes_and_multiple_string_errors():
    source = envelope({'tool': 'web_search', 'args': {'query': 'a "quote" and a slash \\'}},
                      listing('placeholder')).replace('placeholder', r'C:\Project-agent\users\private')
    rejected(source, 'invalid_json', True)


def test_policy_scopes_search_and_shows_both_json_path_forms():
    policy = protocol.request_parts([], TOOLS, 'runtime')['messages'][0]['content']
    assert r'"C:/Project-agent"' in policy and r'"C:\\Project-agent"' in policy
    assert 'weather' in policy and 'web-only' in policy
    assert 'do not request local file or folder tools' in policy
    assert 'roots just because they are listed' in policy
